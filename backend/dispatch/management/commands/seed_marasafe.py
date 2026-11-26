from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from dispatch.models import (
    Guide,
    Incident,
    ParkLocation,
    ResponderContact,
    SmsAlertLog,
    Vehicle,
)
from dispatch.services import format_guide_dispatch_sms, format_ops_sms, normalize_phone


class Command(BaseCommand):
    help = "Idempotently seed Kenyan National Parks, safari fleet, guides, Nairobi Ops desk, and sample incidents."

    def handle(self, *args, **options):
        parks_data = [
            {
                "ussd_option": "1",
                "park_name": "Amboseli National Park",
                "sector_gate": "Kimana Gate",
                "short_code": "AMBO-KIM",
                "latitude": Decimal("-2.652700"),
                "longitude": Decimal("37.260600"),
            },
            {
                "ussd_option": "2",
                "park_name": "Tsavo East National Park",
                "sector_gate": "Voi Gate",
                "short_code": "TSVO-VOI",
                "latitude": Decimal("-3.396100"),
                "longitude": Decimal("38.556100"),
            },
            {
                "ussd_option": "3",
                "park_name": "Lake Nakuru National Park",
                "sector_gate": "Lanet Gate",
                "short_code": "NAKU-LAN",
                "latitude": Decimal("-0.312500"),
                "longitude": Decimal("36.118900"),
            },
            {
                "ussd_option": "4",
                "park_name": "Nairobi National Park",
                "sector_gate": "Main Gate",
                "short_code": "NBO-MAIN",
                "latitude": Decimal("-1.337200"),
                "longitude": Decimal("36.779400"),
            },
        ]

        parks = {}
        for p in parks_data:
            obj, _ = ParkLocation.objects.update_or_create(
                ussd_option=p["ussd_option"],
                defaults=p,
            )
            parks[p["short_code"]] = obj

        vehicles_data = [
            {
                "plate_number": "KDG 412A",
                "call_sign": "Amboseli Cruiser 01",
                "vehicle_type": "4x4 Land Cruiser Extended",
                "home_park": parks["AMBO-KIM"],
            },
            {
                "plate_number": "KDM 809Q",
                "call_sign": "Tsavo Rover 04",
                "vehicle_type": "4x4 Land Cruiser 79",
                "home_park": parks["TSVO-VOI"],
            },
            {
                "plate_number": "KDJ 215M",
                "call_sign": "Nakuru Safari 07",
                "vehicle_type": "4x4 Tour Van High-Roof",
                "home_park": parks["NAKU-LAN"],
            },
            {
                "plate_number": "KDL 904Z",
                "call_sign": "Nairobi Park Unit 02",
                "vehicle_type": "4x4 Land Cruiser Prado",
                "home_park": parks["NBO-MAIN"],
            },
        ]

        vehicles = {}
        for v in vehicles_data:
            obj, _ = Vehicle.objects.update_or_create(
                plate_number=v["plate_number"],
                defaults=v,
            )
            vehicles[v["plate_number"]] = obj

        demo_guide_phone = normalize_phone(getattr(settings, "DEMO_GUIDE_PHONE", "+254712345678"))
        guides_data = [
            {
                "full_name": "Joseph Ole Sankale",
                "phone_number": demo_guide_phone,
                "vehicle": vehicles["KDG 412A"],
                "lodge_partner": "Ol Tukai Lodge",
            },
            {
                "full_name": "Grace Mwangi",
                "phone_number": "+254722456789",
                "vehicle": vehicles["KDM 809Q"],
                "lodge_partner": "Voi Safari Lodge",
            },
            {
                "full_name": "Daniel Kiprop",
                "phone_number": "+254733567890",
                "vehicle": vehicles["KDJ 215M"],
                "lodge_partner": "Sarova Lion Hill",
            },
            {
                "full_name": "Samuel Njoroge",
                "phone_number": "+254745678901",
                "vehicle": vehicles["KDL 904Z"],
                "lodge_partner": "Emakoko Safari Camp",
            },
        ]

        guides = {}
        for g in guides_data:
            obj, _ = Guide.objects.update_or_create(
                phone_number=g["phone_number"],
                defaults=g,
            )
            guides[g["phone_number"]] = obj

        ops_phone = normalize_phone(getattr(settings, "NAIROBI_OPS_PHONE", "+254700112233"))
        responder, _ = ResponderContact.objects.update_or_create(
            role="CENTRAL_OPS",
            defaults={
                "name": "Nairobi Operations Desk",
                "phone_number": ops_phone,
                "is_primary": True,
                "is_active": True,
            },
        )

        if Incident.objects.count() == 0:
            now = timezone.now()
            samples = [
                {
                    "ticket_code": "MSD-101",
                    "incident_type": Incident.IncidentType.GATE_ROUTE_DELAY,
                    "severity": Incident.Severity.MEDIUM,
                    "status": Incident.Status.RESOLVED,
                    "source_channel": Incident.SourceChannel.USSD,
                    "caller_phone": "+254745678901",
                    "reported_plate": "KDL 904Z",
                    "unit_label": "KDL 904Z",
                    "is_unregistered_unit": False,
                    "guide": guides["+254745678901"],
                    "vehicle": vehicles["KDL 904Z"],
                    "park_location": parks["NBO-MAIN"],
                    "dispatch_notes": "Gate queue cleared with KWS warden.",
                    "eta_minutes": 15,
                    "created_offset": timedelta(hours=4),
                    "dispatched_offset": timedelta(hours=3, minutes=52),
                    "resolved_offset": timedelta(hours=3, minutes=20),
                },
                {
                    "ticket_code": "MSD-102",
                    "incident_type": Incident.IncidentType.VEHICLE_BREAKDOWN,
                    "severity": Incident.Severity.HIGH,
                    "status": Incident.Status.DISPATCHED,
                    "source_channel": Incident.SourceChannel.USSD,
                    "caller_phone": "+254722456789",
                    "reported_plate": "KDM 809Q",
                    "unit_label": "KDM 809Q",
                    "is_unregistered_unit": False,
                    "guide": guides["+254722456789"],
                    "vehicle": vehicles["KDM 809Q"],
                    "park_location": parks["TSVO-VOI"],
                    "dispatch_notes": "Recovery Land Cruiser dispatched from Voi Gate.",
                    "eta_minutes": 30,
                    "created_offset": timedelta(minutes=52),
                    "dispatched_offset": timedelta(minutes=44),
                    "resolved_offset": None,
                },
                {
                    "ticket_code": "MSD-103",
                    "incident_type": Incident.IncidentType.MEDICAL_SECURITY,
                    "severity": Incident.Severity.CRITICAL,
                    "status": Incident.Status.OPEN,
                    "source_channel": Incident.SourceChannel.USSD,
                    "caller_phone": demo_guide_phone,
                    "reported_plate": "KDG 412A",
                    "unit_label": "KDG 412A",
                    "is_unregistered_unit": False,
                    "guide": guides[demo_guide_phone],
                    "vehicle": vehicles["KDG 412A"],
                    "park_location": parks["AMBO-KIM"],
                    "dispatch_notes": "",
                    "eta_minutes": None,
                    "created_offset": timedelta(minutes=18),
                    "dispatched_offset": None,
                    "resolved_offset": None,
                },
                {
                    "ticket_code": "MSD-104",
                    "incident_type": Incident.IncidentType.VEHICLE_BREAKDOWN,
                    "severity": Incident.Severity.HIGH,
                    "status": Incident.Status.OPEN,
                    "source_channel": Incident.SourceChannel.USSD,
                    "caller_phone": "+254798112244",
                    "reported_plate": "KCQ 771B",
                    "unit_label": "KCQ 771B",
                    "is_unregistered_unit": True,
                    "guide": None,
                    "vehicle": None,
                    "park_location": parks["NAKU-LAN"],
                    "dispatch_notes": "",
                    "eta_minutes": None,
                    "created_offset": timedelta(minutes=8),
                    "dispatched_offset": None,
                    "resolved_offset": None,
                },
            ]

            for s in samples:
                park = s["park_location"]
                inc = Incident.objects.create(
                    ticket_code=s["ticket_code"],
                    incident_type=s["incident_type"],
                    severity=s["severity"],
                    status=s["status"],
                    source_channel=s["source_channel"],
                    caller_phone=s["caller_phone"],
                    reported_plate=s["reported_plate"],
                    unit_label=s["unit_label"],
                    is_unregistered_unit=s["is_unregistered_unit"],
                    guide=s["guide"],
                    vehicle=s["vehicle"],
                    park_location=park,
                    location_summary=f"{park.park_name} - {park.sector_gate} ({park.latitude}, {park.longitude})",
                    dispatch_notes=s["dispatch_notes"],
                    eta_minutes=s["eta_minutes"],
                    dispatched_at=(now - s["dispatched_offset"]) if s["dispatched_offset"] else None,
                    resolved_at=(now - s["resolved_offset"]) if s["resolved_offset"] else None,
                )
                Incident.objects.filter(pk=inc.pk).update(created_at=now - s["created_offset"])
                inc.refresh_from_db()

                SmsAlertLog.objects.create(
                    incident=inc,
                    recipient_type=SmsAlertLog.RecipientType.RESPONDER,
                    recipient_name=responder.name,
                    recipient_phone=responder.phone_number,
                    message_body=format_ops_sms(inc),
                    status=SmsAlertLog.Status.SIMULATED,
                )
                if inc.status in (Incident.Status.DISPATCHED, Incident.Status.RESOLVED):
                    SmsAlertLog.objects.create(
                        incident=inc,
                        recipient_type=SmsAlertLog.RecipientType.GUIDE,
                        recipient_name=inc.guide.full_name if inc.guide else inc.unit_label,
                        recipient_phone=inc.caller_phone,
                        message_body=format_guide_dispatch_sms(inc),
                        status=SmsAlertLog.Status.SIMULATED,
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {ParkLocation.objects.count()} parks, "
                f"{Vehicle.objects.count()} vehicles, "
                f"{Guide.objects.count()} guides, "
                f"{ResponderContact.objects.count()} responder(s), "
                f"and {Incident.objects.count()} incidents."
            )
        )
