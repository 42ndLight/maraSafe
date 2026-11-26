from .models import Incident, ParkLocation
from .services import create_or_deduplicate_incident, normalize_plate

INCIDENT_TYPE_MENU = {
    "1": (Incident.IncidentType.VEHICLE_BREAKDOWN, "Vehicle Breakdown"),
    "2": (Incident.IncidentType.MEDICAL_SECURITY, "Medical / Security"),
    "3": (Incident.IncidentType.GATE_ROUTE_DELAY, "Gate / Route Delay"),
}

SEVERITY_MENU = {
    "1": (Incident.Severity.CRITICAL, "Critical"),
    "2": (Incident.Severity.HIGH, "High"),
    "3": (Incident.Severity.MEDIUM, "Medium"),
}


def _short_park_label(park: ParkLocation) -> str:
    name = park.park_name.replace("National Park", "NP").strip()
    gate = park.sector_gate.replace(" Gate", "").strip()
    return f"{name} ({gate})"


def process_ussd_session(
    *,
    session_id: str,
    service_code: str,
    phone_number: str,
    text: str,
    source_channel: str = Incident.SourceChannel.USSD,
) -> dict:
    """
    Stateless Africa's Talking USSD state machine supporting `00` Back navigation:
      Step 0 -> Select Incident Type (1, 2, 3)
      Step 1 -> Select Severity (1, 2, 3)
      Step 2 -> Select National Park & Gate (1..N)
      Step 3 -> Enter Vehicle Plate (e.g. KDG 412A) or 0 if unknown
      Step 4 -> Persist Incident, dispatch Nairobi Ops SMS, return END
    """
    parks = list(ParkLocation.objects.filter(is_active=True).order_by("ussd_option"))
    park_map = {p.ussd_option: p for p in parks}

    raw_text = (text or "").strip()
    tokens = [part.strip() for part in raw_text.split("*")] if raw_text != "" else []

    stack: list[str] = []
    error_msg = ""

    for idx, token in enumerate(tokens):
        is_last = idx == len(tokens) - 1
        if token == "00":
            error_msg = ""
            if stack:
                stack.pop()
            continue

        step = len(stack)
        if step == 0:
            if token in INCIDENT_TYPE_MENU:
                stack.append(token)
                error_msg = ""
            elif is_last:
                error_msg = "Invalid option."
        elif step == 1:
            if token in SEVERITY_MENU:
                stack.append(token)
                error_msg = ""
            elif is_last:
                error_msg = "Invalid severity."
        elif step == 2:
            if token in park_map:
                stack.append(token)
                error_msg = ""
            elif is_last:
                error_msg = "Invalid park selection."
        elif step == 3:
            if token == "0":
                stack.append("0")
                error_msg = ""
            else:
                norm_plate = normalize_plate(token)
                if len(norm_plate.replace(" ", "")) >= 3:
                    stack.append(norm_plate)
                    error_msg = ""
                elif is_last:
                    error_msg = "Invalid plate. Enter e.g. KDG 412A or 0."

    current_step = len(stack)

    if current_step == 0:
        header = f"{error_msg}\n" if error_msg else ""
        msg = (
            f"{header}MaraSafe Dispatch\n"
            "Select incident type:\n"
            "1. Vehicle Breakdown\n"
            "2. Medical / Security\n"
            "3. Gate / Route Delay"
        )
        return _con(msg)

    if current_step == 1:
        header = f"{error_msg}\n" if error_msg else ""
        msg = (
            f"{header}Select severity:\n"
            "1. Critical (Immediate)\n"
            "2. High (Urgent)\n"
            "3. Medium (Standard)\n"
            "00. Back"
        )
        return _con(msg)

    if current_step == 2:
        header = f"{error_msg}\n" if error_msg else ""
        park_lines = "\n".join(f"{p.ussd_option}. {_short_park_label(p)}" for p in parks)
        msg = f"{header}Select park & gate:\n{park_lines}\n00. Back"
        return _con(msg)

    if current_step == 3:
        header = f"{error_msg}\n" if error_msg else ""
        msg = (
            f"{header}Enter vehicle plate (e.g. KDG 412A) or 0 if unknown:\n"
            "00. Back"
        )
        return _con(msg)

    # current_step == 4: Create or deduplicate incident
    type_choice, severity_choice, park_choice, plate_choice = stack[:4]
    incident_type, type_label = INCIDENT_TYPE_MENU[type_choice]
    severity, _ = SEVERITY_MENU[severity_choice]
    park_location = park_map[park_choice]
    reported_plate = "" if plate_choice == "0" else plate_choice

    incident, deduplicated = create_or_deduplicate_incident(
        incident_type=incident_type,
        severity=severity,
        park_location=park_location,
        caller_phone=phone_number,
        reported_plate=reported_plate,
        source_channel=source_channel,
        ussd_session_id=session_id,
    )

    if deduplicated:
        msg = (
            f"Existing open ticket {incident.ticket_code} updated.\n"
            "Nairobi Ops already alerted. Stay safe."
        )
    else:
        msg = (
            f"Ticket {incident.ticket_code} logged.\n"
            f"Type: {type_label} ({incident.severity})\n"
            f"Unit: {incident.unit_label}\n"
            f"Loc: {_short_park_label(park_location)}\n"
            "Nairobi Ops alerted."
        )

    return _end(msg, incident=incident, deduplicated=deduplicated)


def _con(message: str) -> dict:
    return {
        "action": "CON",
        "message": message,
        "raw": f"CON {message}",
        "incident": None,
        "deduplicated": False,
    }


def _end(message: str, *, incident: Incident | None = None, deduplicated: bool = False) -> dict:
    return {
        "action": "END",
        "message": message,
        "raw": f"END {message}",
        "incident": incident,
        "deduplicated": deduplicated,
    }
