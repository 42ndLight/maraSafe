from django.contrib import admin
from .models import (
    Guide,
    Incident,
    ParkLocation,
    ResponderContact,
    SmsAlertLog,
    Vehicle,
)


@admin.register(ParkLocation)
class ParkLocationAdmin(admin.ModelAdmin):
    list_display = ("ussd_option", "park_name", "sector_gate", "short_code", "latitude", "longitude", "is_active")
    list_filter = ("is_active",)


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("plate_number", "call_sign", "vehicle_type", "home_park", "is_active")
    search_fields = ("plate_number", "call_sign")
    list_filter = ("is_active", "home_park")


@admin.register(Guide)
class GuideAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_number", "vehicle", "lodge_partner", "is_active")
    search_fields = ("full_name", "phone_number")
    list_filter = ("is_active",)


@admin.register(ResponderContact)
class ResponderContactAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "phone_number", "is_primary", "is_active")


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_code",
        "incident_type",
        "severity",
        "status",
        "unit_label",
        "caller_phone",
        "eta_minutes",
        "created_at",
    )
    list_filter = ("status", "severity", "incident_type", "is_unregistered_unit")
    search_fields = ("ticket_code", "unit_label", "caller_phone", "location_summary")


@admin.register(SmsAlertLog)
class SmsAlertLogAdmin(admin.ModelAdmin):
    list_display = ("incident", "recipient_type", "recipient_phone", "status", "at_message_id", "created_at")
    list_filter = ("status", "recipient_type")
