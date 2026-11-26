import logging
import re
from datetime import timedelta
from zoneinfo import ZoneInfo

import africastalking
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

logger = logging.getLogger(__name__)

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
    """Format <=160-char single-segment SMS for central Nairobi Operations Desk."""
    eat_time = timezone.localtime(incident.created_at or timezone.now(), NAIROBI_TZ).strftime("%H:%M")
    park = incident.park_location
    if park:
        loc = f"{park.short_code} ({float(park.latitude):.4f},{float(park.longitude):.4f})"
    else:
        loc = incident.location_summary[:40]
    type_short = {
        Incident.IncidentType.VEHICLE_BREAKDOWN: "Breakdown",
        Incident.IncidentType.MEDICAL_SECURITY: "Med/Sec",
        Incident.IncidentType.GATE_ROUTE_DELAY: "GateDelay",
    }.get(incident.incident_type, incident.incident_type)

    msg = (
        f"{incident.ticket_code} [{incident.severity}] {type_short} | "
        f"{incident.unit_label} {incident.caller_phone} | "
        f"{loc} @ {eat_time} EAT"
    )
    return msg[:160]


def format_guide_dispatch_sms(incident: Incident) -> str:
    """Format <=160-char single-segment SMS for guide when ticket is DISPATCHED."""
    eta_part = f" ETA {incident.eta_minutes}m." if incident.eta_minutes else ""
    prefix = f"MaraSafe {incident.ticket_code} DISPATCHED.{eta_part}"
    note = (incident.dispatch_notes or "").strip()
    if note:
        available = max(0, 160 - len(prefix) - len(" Note: "))
        if available >= 8:
            prefix = f"{prefix} Note: {note[:available]}"
    return prefix[:160]


def send_sms_via_africastalking(recipient_phone: str, message_body: str) -> tuple[str, str, str]:
    """
    Send SMS via Africa's Talking SDK.
    Returns (status, at_message_id, error_message).
    """
    username = (getattr(settings, "AT_USERNAME", "") or "").strip()
    api_key = (getattr(settings, "AT_API_KEY", "") or "").strip()
    sender_id = (getattr(settings, "AT_SENDER_ID", "") or "").strip()

    if not username or not api_key or api_key == "your_africastalking_api_key":
        return (
            SmsAlertLog.Status.FAILED,
            "",
            "Missing AT_USERNAME or AT_API_KEY configuration.",
        )

    try:
        africastalking.initialize(username, api_key)
        sms_client = africastalking.SMS
        kwargs = {
            "message": message_body[:160],
            "recipients": [recipient_phone],
        }
        if sender_id:
            kwargs["sender_id"] = sender_id

        response = sms_client.send(**kwargs)
        msg_data = response.get("SMSMessageData", {}) if isinstance(response, dict) else {}
        recipients = msg_data.get("Recipients", [])
        if not recipients:
            detail = msg_data.get("Message") or str(response)
            return SmsAlertLog.Status.FAILED, "", detail

        first = recipients[0]
        status_code = int(first.get("statusCode", 0) or 0)
        at_msg_id = first.get("messageId", "") or ""
        at_status = first.get("status", "")

        if status_code in (100, 101, 102) or str(at_status).lower() in ("success", "sent", "queued"):
            return SmsAlertLog.Status.SENT, at_msg_id, ""

        return (
            SmsAlertLog.Status.FAILED,
            at_msg_id,
            f"AT status {status_code}: {at_status}",
        )
    except Exception as exc:
        logger.exception("Africa's Talking SMS dispatch failed for %s", recipient_phone)
        return SmsAlertLog.Status.FAILED, "", str(exc)


def log_or_dispatch_sms(
    *,
    incident: Incident,
    recipient_type: str,
    recipient_name: str,
    recipient_phone: str,
    message_body: str,
) -> SmsAlertLog:
    sms_status, at_message_id, error_message = send_sms_via_africastalking(
        recipient_phone=recipient_phone,
        message_body=message_body,
    )
    return SmsAlertLog.objects.create(
        incident=incident,
        recipient_type=recipient_type,
        recipient_name=recipient_name,
        recipient_phone=recipient_phone,
        message_body=message_body[:160],
        status=sms_status,
        at_message_id=at_message_id,
        error_message=error_message,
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
