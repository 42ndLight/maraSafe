from rest_framework import serializers

from .models import (
    Guide,
    Incident,
    ParkLocation,
    ResponderContact,
    SmsAlertLog,
    Vehicle,
)
from .services import VALID_ETA_MINUTES


class ParkLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParkLocation
        fields = (
            "id",
            "ussd_option",
            "park_name",
            "sector_gate",
            "short_code",
            "latitude",
            "longitude",
            "is_active",
        )


class VehicleSerializer(serializers.ModelSerializer):
    home_park_name = serializers.CharField(source="home_park.park_name", read_only=True, default="")

    class Meta:
        model = Vehicle
        fields = (
            "id",
            "plate_number",
            "call_sign",
            "vehicle_type",
            "home_park",
            "home_park_name",
            "is_active",
        )


class GuideSerializer(serializers.ModelSerializer):
    vehicle_plate = serializers.CharField(source="vehicle.plate_number", read_only=True, default="")

    class Meta:
        model = Guide
        fields = (
            "id",
            "full_name",
            "phone_number",
            "vehicle",
            "vehicle_plate",
            "lodge_partner",
            "is_active",
        )


class ResponderContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResponderContact
        fields = ("id", "name", "role", "phone_number", "is_primary", "is_active")


class SmsAlertLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SmsAlertLog
        fields = (
            "id",
            "recipient_type",
            "recipient_name",
            "recipient_phone",
            "message_body",
            "status",
            "at_message_id",
            "error_message",
            "created_at",
            "updated_at",
        )


class IncidentSerializer(serializers.ModelSerializer):
    guide_name = serializers.SerializerMethodField()
    park_location = ParkLocationSerializer(read_only=True)
    sms_logs = SmsAlertLogSerializer(many=True, read_only=True)

    class Meta:
        model = Incident
        fields = (
            "id",
            "ticket_code",
            "incident_type",
            "severity",
            "status",
            "source_channel",
            "caller_phone",
            "reported_plate",
            "unit_label",
            "is_unregistered_unit",
            "guide_name",
            "park_location",
            "location_summary",
            "ussd_session_id",
            "duplicate_hits",
            "dispatch_notes",
            "eta_minutes",
            "sms_logs",
            "created_at",
            "dispatched_at",
            "resolved_at",
        )

    def get_guide_name(self, obj: Incident) -> str:
        return obj.guide.full_name if obj.guide else "Unregistered Caller"


class IncidentCreateSerializer(serializers.Serializer):
    incident_type = serializers.ChoiceField(choices=Incident.IncidentType.choices)
    severity = serializers.ChoiceField(choices=Incident.Severity.choices)
    park_location_id = serializers.IntegerField()
    caller_phone = serializers.CharField(max_length=20)
    reported_plate = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    source_channel = serializers.ChoiceField(
        choices=Incident.SourceChannel.choices,
        required=False,
        default=Incident.SourceChannel.DASHBOARD,
    )
    dispatch_notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_park_location_id(self, value: int) -> int:
        if not ParkLocation.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Selected Kenyan National Park location was not found.")
        return value


class IncidentStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Incident.Status.choices)
    dispatch_notes = serializers.CharField(required=False, allow_blank=True, default="")
    eta_minutes = serializers.ChoiceField(
        choices=[(m, f"{m} min") for m in VALID_ETA_MINUTES],
        required=False,
        allow_null=True,
        default=None,
    )
    notify_guide = serializers.BooleanField(required=False, default=True)
