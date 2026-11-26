from django.test import TestCase
from rest_framework.test import APIClient

from dispatch.management.commands.seed_marasafe import Command as SeedCommand
from dispatch.models import Incident, ParkLocation, SmsAlertLog


class Phase2ApiTests(TestCase):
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

    def test_create_incident_manual_plate_and_deduplication(self):
        park = ParkLocation.objects.get(ussd_option="1")
        payload = {
            "incident_type": "VEHICLE_BREAKDOWN",
            "severity": "HIGH",
            "park_location_id": park.id,
            "caller_phone": "0799000111",
            "reported_plate": "kdz 999x",
            "source_channel": "USSD",
        }
        res1 = self.client.post("/api/incidents/", payload, format="json")
        self.assertEqual(res1.status_code, 201)
        data1 = res1.json()
        self.assertEqual(data1["ticket_code"], "MSD-105")
        self.assertEqual(data1["unit_label"], "KDZ 999X")
        self.assertTrue(data1["is_unregistered_unit"])
        self.assertFalse(data1["deduplicated"])
        self.assertEqual(len(data1["sms_logs"]), 1)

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

    def test_status_transition_dispatch_with_eta_and_guide_sms(self):
        open_inc = Incident.objects.filter(status=Incident.Status.OPEN).first()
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
        self.assertTrue(
            any(log["recipient_type"] == "GUIDE" for log in data["sms_logs"])
        )

        # Resolve works
        res_done = self.client.patch(
            f"/api/incidents/{open_inc.id}/status/",
            {"status": "RESOLVED"},
            format="json",
        )
        self.assertEqual(res_done.status_code, 200)
        self.assertEqual(res_done.json()["status"], "RESOLVED")

        # Re-opening RESOLVED fails with 400
        res_bad = self.client.patch(
            f"/api/incidents/{open_inc.id}/status/",
            {"status": "OPEN"},
            format="json",
        )
        self.assertEqual(res_bad.status_code, 400)
