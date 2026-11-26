import json

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Guide,
    Incident,
    ParkLocation,
    ResponderContact,
    SmsAlertLog,
    Vehicle,
)
from .serializers import (
    GuideSerializer,
    IncidentCreateSerializer,
    IncidentSerializer,
    IncidentStatusUpdateSerializer,
    ParkLocationSerializer,
    ResponderContactSerializer,
    VehicleSerializer,
)
from .services import create_or_deduplicate_incident, transition_incident_status
from .ussd import process_ussd_session


def _extract_payload(request) -> dict:
    if request.POST:
        return request.POST.dict()
    if request.body:
        try:
            parsed = json.loads(request.body.decode("utf-8"))
            if isinstance(parsed, dict):
                return parsed
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    return {}


@api_view(["GET"])
def health_check(request):
    """Verify Django, SQLite connectivity, and Africa's Talking configuration state."""
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            cursor.fetchone()
    except Exception:
        db_ok = False

    return Response(
        {
            "status": "ok" if db_ok else "degraded",
            "service": "marasafe-dispatch",
            "database": "sqlite3" if db_ok else "error",
            "simulation_mode": settings.AT_SIMULATION_MODE,
            "ussd_code": settings.AT_USSD_CODE,
            "timestamp": timezone.now().isoformat(),
        },
        status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@csrf_exempt
@require_POST
def ussd_webhook(request):
    """
    Africa's Talking USSD Webhook (`application/x-www-form-urlencoded` or JSON).
    Returns plain text prefixed strictly with `CON ` or `END `.
    """
    payload = _extract_payload(request)
    session_id = str(payload.get("sessionId", "") or "")
    service_code = str(payload.get("serviceCode", settings.AT_USSD_CODE) or "")
    phone_number = str(payload.get("phoneNumber", "") or "")
    text = str(payload.get("text", "") or "")

    result = process_ussd_session(
        session_id=session_id,
        service_code=service_code,
        phone_number=phone_number,
        text=text,
        source_channel=Incident.SourceChannel.USSD,
    )
    return HttpResponse(result["raw"], content_type="text/plain; charset=utf-8", status=200)


@csrf_exempt
@require_POST
def sms_delivery_webhook(request):
    """
    Africa's Talking SMS Delivery Report Webhook (`id`, `status`, `phoneNumber`, `failureReason`).
    Updates matching SmsAlertLog status cleanly and returns HTTP 200 OK.
    """
    payload = _extract_payload(request)
    at_message_id = str(payload.get("id", "") or "").strip()
    delivery_status = str(payload.get("status", "") or "").strip()
    failure_reason = str(payload.get("failureReason", "") or "").strip()

    updated = False
    if at_message_id:
        log = SmsAlertLog.objects.filter(at_message_id=at_message_id).first()
        if log:
            norm_status = delivery_status.lower()
            if norm_status in ("success", "delivered"):
                log.status = SmsAlertLog.Status.DELIVERED
                log.error_message = ""
            elif norm_status in ("sent", "buffered", "submitted"):
                log.status = SmsAlertLog.Status.SENT
            elif norm_status in ("failed", "rejected"):
                log.status = SmsAlertLog.Status.FAILED
                if failure_reason:
                    log.error_message = failure_reason
            log.save(update_fields=["status", "error_message", "updated_at"])
            updated = True

    return JsonResponse({"received": True, "updated": updated}, status=200)


class UssdSimulateView(APIView):
    """REST JSON interface to the USSD state machine for UI previews & integration tests."""

    def post(self, request):
        session_id = str(request.data.get("sessionId", "SIM_SESSION") or "SIM_SESSION")
        service_code = str(request.data.get("serviceCode", settings.AT_USSD_CODE) or settings.AT_USSD_CODE)
        phone_number = str(request.data.get("phoneNumber", "") or "")
        text = str(request.data.get("text", "") or "")

        result = process_ussd_session(
            session_id=session_id,
            service_code=service_code,
            phone_number=phone_number,
            text=text,
            source_channel=Incident.SourceChannel.SIMULATOR,
        )

        incident_payload = None
        if result["incident"] is not None:
            incident_payload = IncidentSerializer(result["incident"]).data
            incident_payload["deduplicated"] = result["deduplicated"]

        return Response(
            {
                "action": result["action"],
                "message": result["message"],
                "raw": result["raw"],
                "deduplicated": result["deduplicated"],
                "incident": incident_payload,
            },
            status=status.HTTP_200_OK,
        )


class IncidentListCreateView(APIView):
    def get(self, request):
        queryset = (
            Incident.objects.select_related("guide", "vehicle", "park_location")
            .prefetch_related("sms_logs")
            .all()
        )

        status_filter = request.query_params.get("status", "").strip().upper()
        severity_filter = request.query_params.get("severity", "").strip().upper()
        type_filter = request.query_params.get("incident_type", "").strip().upper()
        search_q = request.query_params.get("q", "").strip()

        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if severity_filter:
            queryset = queryset.filter(severity=severity_filter)
        if type_filter:
            queryset = queryset.filter(incident_type=type_filter)
        if search_q:
            queryset = queryset.filter(
                Q(ticket_code__icontains=search_q)
                | Q(unit_label__icontains=search_q)
                | Q(caller_phone__icontains=search_q)
                | Q(location_summary__icontains=search_q)
                | Q(guide__full_name__icontains=search_q)
            )

        all_incidents = Incident.objects.all()
        summary = {
            "total": all_incidents.count(),
            "open": all_incidents.filter(status=Incident.Status.OPEN).count(),
            "dispatched": all_incidents.filter(status=Incident.Status.DISPATCHED).count(),
            "resolved": all_incidents.filter(status=Incident.Status.RESOLVED).count(),
            "critical_active": all_incidents.filter(
                severity=Incident.Severity.CRITICAL
            )
            .exclude(status=Incident.Status.RESOLVED)
            .count(),
        }

        serializer = IncidentSerializer(queryset, many=True)
        return Response({"summary": summary, "results": serializer.data})

    def post(self, request):
        serializer = IncidentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        park_location = get_object_or_404(ParkLocation, id=data["park_location_id"], is_active=True)
        incident, deduplicated = create_or_deduplicate_incident(
            incident_type=data["incident_type"],
            severity=data["severity"],
            park_location=park_location,
            caller_phone=data["caller_phone"],
            reported_plate=data.get("reported_plate", ""),
            source_channel=data.get("source_channel", Incident.SourceChannel.DASHBOARD),
            dispatch_notes=data.get("dispatch_notes", ""),
        )
        payload = IncidentSerializer(incident).data
        payload["deduplicated"] = deduplicated
        return Response(
            payload,
            status=status.HTTP_200_OK if deduplicated else status.HTTP_201_CREATED,
        )


class IncidentStatusUpdateView(APIView):
    def patch(self, request, pk: int):
        incident = get_object_or_404(Incident, pk=pk)
        serializer = IncidentStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            updated = transition_incident_status(
                incident=incident,
                new_status=data["status"],
                dispatch_notes=data.get("dispatch_notes", ""),
                eta_minutes=data.get("eta_minutes"),
                notify_guide=data.get("notify_guide", True),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(IncidentSerializer(updated).data, status=status.HTTP_200_OK)


class FleetOverviewView(APIView):
    def get(self, request):
        parks = ParkLocation.objects.filter(is_active=True)
        vehicles = Vehicle.objects.select_related("home_park").filter(is_active=True)
        guides = Guide.objects.select_related("vehicle").filter(is_active=True)
        responders = ResponderContact.objects.filter(is_active=True)

        return Response(
            {
                "parks": ParkLocationSerializer(parks, many=True).data,
                "vehicles": VehicleSerializer(vehicles, many=True).data,
                "guides": GuideSerializer(guides, many=True).data,
                "responders": ResponderContactSerializer(responders, many=True).data,
            }
        )
