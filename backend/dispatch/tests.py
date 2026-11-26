from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from dispatch.management.commands.seed_marasafe import Command as SeedCommand
from dispatch.models import Incident, ParkLocation, SmsAlertLog
from dispatch.services import format_guide_dispatch_sms, format_ops_sms


class Phase2And3Tests(TestCase):
    def setUp(self):
        SeedCommand().handle()
        self.client = APIClient()

    def test_seed_is_idempotent(self):
        SeedCommand().handle()
        self.assertEqual(ParkLocation.objects.count(), 4)
        self.assertEqual(Incident.objects.count(), 4)

    def test_health_and_fleet_endpoints(self):
        health = self.client.get("/api/health/")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["database"], "sqlite3")

        fleet = self.client.get("/api/fleet/")
        self.assertEqual(fleet.status_code, 200)
        body = fleet.json()
        self.assertEqual(len(body["parks"]), 4)
        self.assertEqual(len(body["vehicles"]), 4)
        self.assertEqual(len(body["guides"]), 4)
        self.assertEqual(len(body["responders"]), 1)

    @patch("africastalking.SMSService.send")
    def test_create_incident_manual_plate_and_deduplication(self, mock_sms):
        mock_sms.return_value = {
            "SMSMessageData": {
                "Message": "Sent to 1/1",
                "Recipients": [
                    {
                        "statusCode": 101,
                        "number": "+254700112233",
                        "status": "Success",
                        "messageId": "ATXid_test_105",
                    }
                ],
            }
        }
        park = ParkLocation.objects.get(ussd_option="1")
        payload = {
            "incident_type": "VEHICLE_BREAKDOWN",
            "severity": "HIGH",
            "park_location_id": park.id,
            "caller_phone": "0799000111",
            "reported_plate": "kdz 999x",
            "source_channel": "USSD",
        }
        with self.settings(AT_USERNAME="sandbox", AT_API_KEY="test-key", AT_SENDER_ID="22545"):
            res1 = self.client.post("/api/incidents/", payload, format="json")
        self.assertEqual(res1.status_code, 201)
        data1 = res1.json()
        self.assertEqual(data1["ticket_code"], "MSD-105")
        self.assertEqual(data1["unit_label"], "KDZ 999X")
        self.assertTrue(data1["is_unregistered_unit"])
        self.assertEqual(data1["sms_logs"][0]["status"], "SENT")
        self.assertEqual(data1["sms_logs"][0]["at_message_id"], "ATXid_test_105")
        self.assertLessEqual(len(data1["sms_logs"][0]["message_body"]), 160)

        # Duplicate within 3 minutes should update MSD-105 and suppress SMS blast
        payload["severity"] = "CRITICAL"
        res2 = self.client.post("/api/incidents/", payload, format="json")
        self.assertEqual(res2.status_code, 200)
        data2 = res2.json()
        self.assertEqual(data2["ticket_code"], "MSD-105")
        self.assertTrue(data2["deduplicated"])
        self.assertEqual(data2["duplicate_hits"], 1)
        self.assertEqual(data2["severity"], "CRITICAL")
        self.assertEqual(
            SmsAlertLog.objects.filter(
                incident_id=data1["id"], status=SmsAlertLog.Status.SUPPRESSED
            ).count(),
            1,
        )

    @patch("africastalking.SMSService.send")
    def test_status_transition_dispatch_with_eta_and_guide_sms(self, mock_sms):
        mock_sms.return_value = {
            "SMSMessageData": {
                "Recipients": [
                    {"statusCode": 101, "status": "Success", "messageId": "ATXid_guide_1"}
                ]
            }
        }
        open_inc = Incident.objects.filter(status=Incident.Status.OPEN).first()
        with self.settings(AT_USERNAME="sandbox", AT_API_KEY="test-key", AT_SENDER_ID="22545"):
            res = self.client.patch(
                f"/api/incidents/{open_inc.id}/status/",
                {
                    "status": "DISPATCHED",
                    "dispatch_notes": "Ranger Unit 2 dispatched from Kimana Gate.",
                    "eta_minutes": 15,
                },
                format="json",
            )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "DISPATCHED")
        self.assertEqual(data["eta_minutes"], 15)
        guide_logs = [log for log in data["sms_logs"] if log["recipient_type"] == "GUIDE"]
        self.assertEqual(len(guide_logs), 1)
        self.assertEqual(guide_logs[0]["status"], "SENT")
        self.assertLessEqual(len(guide_logs[0]["message_body"]), 160)

        res_done = self.client.patch(
            f"/api/incidents/{open_inc.id}/status/",
            {"status": "RESOLVED"},
            format="json",
        )
        self.assertEqual(res_done.status_code, 200)
        self.assertEqual(res_done.json()["status"], "RESOLVED")

        res_bad = self.client.patch(
            f"/api/incidents/{open_inc.id}/status/",
            {"status": "OPEN"},
            format="json",
        )
        self.assertEqual(res_bad.status_code, 400)

    def test_ussd_webhook_flow_with_back_navigation_and_failed_sms_fallback(self):
        # Step 1: Dial
        r1 = self.client.post(
            "/api/webhooks/ussd/",
            {"sessionId": "AT_1", "serviceCode": "*384*52284#", "phoneNumber": "+254799112233", "text": ""},
        )
        self.assertEqual(r1.status_code, 200)
        self.assertIn("text/plain", r1["Content-Type"])
        self.assertTrue(r1.content.decode().startswith("CON MaraSafe Dispatch"))

        # Step 2: Severity
        r2 = self.client.post(
            "/api/webhooks/ussd/",
            {"sessionId": "AT_1", "serviceCode": "*384*52284#", "phoneNumber": "+254799112233", "text": "2"},
        )
        self.assertTrue(r2.content.decode().startswith("CON Select severity:"))

        # Step 3: Park selection after going back with 00 and choosing 1 -> 1 -> 2
        r3 = self.client.post(
            "/api/webhooks/ussd/",
            {"sessionId": "AT_1", "serviceCode": "*384*52284#", "phoneNumber": "+254799112233", "text": "2*1*00*2*2"},
        )
        self.assertTrue(r3.content.decode().startswith("CON Enter vehicle plate"))

        # Step 4: Submit registered plate kdg412a without spaces -> matches KDG 412A; missing key logs FAILED safely
        with self.settings(AT_API_KEY=""):
            r4 = self.client.post(
                "/api/webhooks/ussd/",
                {
                    "sessionId": "AT_1",
                    "serviceCode": "*384*52284#",
                    "phoneNumber": "+254799112233",
                    "text": "2*1*00*2*2*kdg412a",
                },
            )
        body = r4.content.decode()
        self.assertTrue(body.startswith("END Ticket MSD-105 logged."))
        self.assertIn("Unit: KDG 412A", body)

        inc = Incident.objects.get(ticket_code="MSD-105")
        self.assertFalse(inc.is_unregistered_unit)
        self.assertEqual(inc.park_location.short_code, "TSVO-VOI")
        self.assertEqual(inc.sms_logs.first().status, SmsAlertLog.Status.FAILED)

    def test_ussd_simulate_and_sms_delivery_webhook(self):
        with patch("africastalking.SMSService.send") as mock_send:
            mock_send.return_value = {
                "SMSMessageData": {
                    "Recipients": [
                        {"statusCode": 101, "status": "Success", "messageId": "ATXid_dlr_999"}
                    ]
                }
            }
            with self.settings(AT_USERNAME="sandbox", AT_API_KEY="test-key"):
                sim = self.client.post(
                    "/api/ussd/simulate/",
                    {"sessionId": "SIM_99", "phoneNumber": "+254788112233", "text": "1*2*4*0"},
                    format="json",
                )
        self.assertEqual(sim.status_code, 200)
        sim_data = sim.json()
        self.assertEqual(sim_data["action"], "END")
        self.assertEqual(sim_data["incident"]["unit_label"], "UNREGISTERED_UNIT")

        # Delivery webhook marks SmsAlertLog DELIVERED
        dlr = self.client.post(
            "/api/webhooks/sms/delivery/",
            {"id": "ATXid_dlr_999", "status": "Success", "phoneNumber": "+254700112233"},
        )
        self.assertEqual(dlr.status_code, 200)
        self.assertTrue(dlr.json()["updated"])
        log = SmsAlertLog.objects.get(at_message_id="ATXid_dlr_999")
        self.assertEqual(log.status, SmsAlertLog.Status.DELIVERED)

    def test_sms_formatters_never_exceed_160_chars(self):
        inc = Incident.objects.first()
        inc.dispatch_notes = "A" * 200
        self.assertLessEqual(len(format_ops_sms(inc)), 160)
        self.assertLessEqual(len(format_guide_dispatch_sms(inc)), 160)
