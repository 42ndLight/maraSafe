import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import (
    Guide,
    Incident,
    ParkLocation,
    ResponderContact,
    SmsAlertLog,
    Vehicle,
)

NAIROBI_TZ = ZoneInfo("Africa/Nairobi")
DEDUP_WINDOW_MINUTES = 3
VALID_ETA_MINUTES = (15, 30, 45)
SEVERITY_RANK = {
    Incident.Severity.MEDIUM: 1,
    Incident.Severity.HIGH: 2,
    Incident.Severity.CRITICAL: 3,
}
ALLOWED_TRANSITIONS = {
    Incident.Status.OPEN: {Incident.Status.DISPATCHED, Incident.Status.RESOLVED},
    Incident.Status.DISPATCHED: {Incident.Status.RESOLVED},
    Incident.Status.RESOLVED: set(),
}


def normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", (phone or "").strip())
    if not cleaned:
        return ""
    if cleaned.startswith("0") and len(cleaned) == 10:
        return "+254" + cleaned[1:]
    if cleaned.startswith("254") and not cleaned.startswith("+"):
        return "+" + cleaned
    if not cleaned.startswith("+") and cleaned.isdigit():
        return "+" + cleaned
    return cleaned


def normalize_plate(plate: str) -> str:
    cleaned = re.sub(r"\s+", " ", (plate or "").strip()).upper()
    if cleaned in ("", "0", "NONE", "UNKNOWN"):
        return ""
    return cleaned[:20]


def generate_next_ticket_code() -> str:
    last_code = (
        Incident.objects.order_by("-id").values_list("ticket_code", flat=True).first()
    )
    next_number = 101
    if last_code and "-" in last_code:
        try:
            next_number = max(101, int(last_code.split("-")[-1]) + 1)
        except ValueError:
            next_number = 101 + Incident.objects.count()
    elif Incident.objects.exists():
        next_number = 101 + Incident.objects.count()

    while Incident.objects.filter(ticket_code=f"MSD-{next_number}").exists():
        next_number += 1
    return f"MSD-{next_number}"


def get_primary_responder() -> tuple[str, str]:
    responder = (
        ResponderContact.objects.filter(is_active=True, is_primary=True).first()
        or ResponderContact.objects.filter(is_active=True).first()
    )
    if responder:
        return responder.name, responder.phone_number
    return "Nairobi Operations Desk", settings.NAIROBI_OPS_PHONE


def format_ops_sms(incident: Incident) -> str:
    eat_time = timezone.localtime(incident.created_at or timezone.now(), NAIROBI_TZ).strftime("%H:%M")
    park = incident.park_location
    if park:
        loc = f"{park.short_code} ({park.latitude},{park.longitude})"
    else:
        loc = incident.location_summary[:55]
    type_short = {
        Incident.IncidentType.VEHICLE_BREAKDOWN: "Breakdown",
        Incident.IncidentType.MEDICAL_SECURITY: "Med/Sec",
        Incident.IncidentType.GATE_ROUTE_DELAY: "GateDelay",
    }.get(incident.incident_type, incident.incident_type)

    return (
        f"MARASAFE [{incident.severity}] {incident.ticket_code} | "
        f"{type_short} | {incident.unit_label} ({incident.caller_phone}) | "
        f"{loc} @ {eat_time} EAT"
    )


def format_guide_dispatch_sms(incident: Incident) -> str:
    eta_part = f" ETA {incident.eta_minutes}m." if incident.eta_minutes else ""
    note_part = f" Note: {incident.dispatch_notes.strip()[:60]}" if incident.dispatch_notes.strip() else ""
    return (
        f"MaraSafe {incident.ticket_code}: Help DISPATCHED.{eta_part}{note_part} "
        f"Stay near {incident.unit_label}."
    )


def log_or_dispatch_sms(
    *,
    incident: Incident,
    recipient_type: str,
    recipient_name: str,
    recipient_phone: str,
    message_body: str,
) -> SmsAlertLog:
    """
    Phase 2 records SMS dispatches in SmsAlertLog in SIMULATED mode.
    Phase 3 wires live Africa's Talking SDK sending into this gateway.
    """
    return SmsAlertLog.objects.create(
        incident=incident,
        recipient_type=recipient_type,
        recipient_name=recipient_name,
        recipient_phone=recipient_phone,
        message_body=message_body,
        status=SmsAlertLog.Status.SIMULATED,
    )


@transaction.atomic
def create_or_deduplicate_incident(
    *,
    incident_type: str,
    severity: str,
    park_location: ParkLocation,
    caller_phone: str,
    reported_plate: str = "",
    source_channel: str = Incident.SourceChannel.DASHBOARD,
    ussd_session_id: str = "",
    dispatch_notes: str = "",
) -> tuple[Incident, bool]:
    norm_phone = normalize_phone(caller_phone)
    norm_plate = normalize_plate(reported_plate)
    cutoff = timezone.now() - timedelta(minutes=DEDUP_WINDOW_MINUTES)

    existing = (
        Incident.objects.select_for_update()
        .filter(
            caller_phone=norm_phone,
            incident_type=incident_type,
            status=Incident.Status.OPEN,
            created_at__gte=cutoff,
        )
        .order_by("-created_at")
        .first()
    )
    if existing:
        existing.duplicate_hits += 1
        if SEVERITY_RANK.get(severity, 0) > SEVERITY_RANK.get(existing.severity, 0):
            existing.severity = severity
        existing.save(update_fields=["duplicate_hits", "severity"])

        responder_name, responder_phone = get_primary_responder()
        SmsAlertLog.objects.create(
            incident=existing,
            recipient_type=SmsAlertLog.RecipientType.RESPONDER,
            recipient_name=responder_name,
            recipient_phone=responder_phone,
            message_body=f"[DEDUP SUPPRESSED #{existing.duplicate_hits}] {existing.ticket_code}",
            status=SmsAlertLog.Status.SUPPRESSED,
        )
        return existing, True

    guide = Guide.objects.select_related("vehicle").filter(phone_number=norm_phone, is_active=True).first()
    vehicle = None
    if norm_plate:
        compact_plate = norm_plate.replace(" ", "")
        for candidate in Vehicle.objects.filter(is_active=True):
            if candidate.plate_number.replace(" ", "").upper() == compact_plate:
                vehicle = candidate
                break

    if not vehicle and not norm_plate and guide and guide.vehicle and guide.vehicle.is_active:
        vehicle = guide.vehicle

    if vehicle:
        unit_label = vehicle.plate_number
        is_unregistered_unit = False
    elif norm_plate:
        unit_label = norm_plate
        is_unregistered_unit = True
    else:
        unit_label = "UNREGISTERED_UNIT"
        is_unregistered_unit = True

    location_summary = (
        f"{park_location.park_name} - {park_location.sector_gate} "
        f"({park_location.latitude}, {park_location.longitude})"
    )

    incident = Incident.objects.create(
        ticket_code=generate_next_ticket_code(),
        incident_type=incident_type,
        severity=severity,
        status=Incident.Status.OPEN,
        source_channel=source_channel,
        caller_phone=norm_phone,
        reported_plate=norm_plate,
        unit_label=unit_label,
        is_unregistered_unit=is_unregistered_unit,
        guide=guide,
        vehicle=vehicle,
        park_location=park_location,
        location_summary=location_summary,
        ussd_session_id=ussd_session_id,
        dispatch_notes=dispatch_notes.strip(),
    )

    responder_name, responder_phone = get_primary_responder()
    log_or_dispatch_sms(
        incident=incident,
        recipient_type=SmsAlertLog.RecipientType.RESPONDER,
        recipient_name=responder_name,
        recipient_phone=responder_phone,
        message_body=format_ops_sms(incident),
    )

    return incident, False


@transaction.atomic
def transition_incident_status(
    *,
    incident: Incident,
    new_status: str,
    dispatch_notes: str = "",
    eta_minutes: int | None = None,
    notify_guide: bool = True,
) -> Incident:
    allowed = ALLOWED_TRANSITIONS.get(incident.status, set())
    if new_status not in allowed:
        raise ValueError(
            f"Cannot transition ticket {incident.ticket_code} from {incident.status} to {new_status}."
        )

    if eta_minutes is not None and eta_minutes not in VALID_ETA_MINUTES:
        raise ValueError(f"eta_minutes must be one of {VALID_ETA_MINUTES}.")

    now = timezone.now()
    incident.status = new_status
    if dispatch_notes is not None and dispatch_notes.strip():
        incident.dispatch_notes = dispatch_notes.strip()

    if new_status == Incident.Status.DISPATCHED:
        incident.dispatched_at = now
        if eta_minutes is not None:
            incident.eta_minutes = eta_minutes
    elif new_status == Incident.Status.RESOLVED:
        incident.resolved_at = now

    incident.save()

    if new_status == Incident.Status.DISPATCHED and notify_guide and incident.caller_phone:
        guide_name = incident.guide.full_name if incident.guide else incident.unit_label
        log_or_dispatch_sms(
            incident=incident,
            recipient_type=SmsAlertLog.RecipientType.GUIDE,
            recipient_name=guide_name,
            recipient_phone=incident.caller_phone,
            message_body=format_guide_dispatch_sms(incident),
        )

    return incident
