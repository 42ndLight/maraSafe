from django.db import models


class ParkLocation(models.Model):
    ussd_option = models.CharField(max_length=4, unique=True)
    park_name = models.CharField(max_length=100)
    sector_gate = models.CharField(max_length=100)
    short_code = models.CharField(max_length=24, unique=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["ussd_option"]

    def __str__(self) -> str:
        return f"{self.ussd_option}. {self.park_name} ({self.sector_gate})"


class Vehicle(models.Model):
    plate_number = models.CharField(max_length=20, unique=True, db_index=True)
    call_sign = models.CharField(max_length=30)
    vehicle_type = models.CharField(max_length=50)
    home_park = models.ForeignKey(
        ParkLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicles",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["plate_number"]

    def __str__(self) -> str:
        return f"{self.plate_number} ({self.call_sign})"


class Guide(models.Model):
    full_name = models.CharField(max_length=100)
    phone_number = models.CharField(max_length=20, unique=True, db_index=True)
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="guides",
    )
    lodge_partner = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.phone_number})"


class ResponderContact(models.Model):
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=50, default="CENTRAL_OPS")
    phone_number = models.CharField(max_length=20)
    is_primary = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-is_primary", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.phone_number})"


class Incident(models.Model):
    class IncidentType(models.TextChoices):
        VEHICLE_BREAKDOWN = "VEHICLE_BREAKDOWN", "Vehicle Breakdown"
        MEDICAL_SECURITY = "MEDICAL_SECURITY", "Medical / Security"
        GATE_ROUTE_DELAY = "GATE_ROUTE_DELAY", "Gate / Route Delay"

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        DISPATCHED = "DISPATCHED", "Dispatched"
        RESOLVED = "RESOLVED", "Resolved"

    class SourceChannel(models.TextChoices):
        USSD = "USSD", "USSD"
        SIMULATOR = "SIMULATOR", "Simulator"
        DASHBOARD = "DASHBOARD", "Dashboard"

    ticket_code = models.CharField(max_length=16, unique=True, db_index=True)
    incident_type = models.CharField(
        max_length=30,
        choices=IncidentType.choices,
        db_index=True,
    )
    severity = models.CharField(
        max_length=20,
        choices=Severity.choices,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    source_channel = models.CharField(
        max_length=20,
        choices=SourceChannel.choices,
        default=SourceChannel.USSD,
    )
    caller_phone = models.CharField(max_length=20, db_index=True)
    reported_plate = models.CharField(max_length=20, blank=True)
    unit_label = models.CharField(max_length=40)
    is_unregistered_unit = models.BooleanField(default=False)

    guide = models.ForeignKey(
        Guide,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidents",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incidents",
    )
    park_location = models.ForeignKey(
        ParkLocation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incidents",
    )
    location_summary = models.CharField(max_length=160)
    ussd_session_id = models.CharField(max_length=100, blank=True, db_index=True)
    duplicate_hits = models.IntegerField(default=0)
    dispatch_notes = models.TextField(blank=True)
    eta_minutes = models.IntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["caller_phone", "incident_type", "status", "created_at"],
                name="idx_incident_dedup",
            )
        ]

    def __str__(self) -> str:
        return f"{self.ticket_code} [{self.severity}] {self.incident_type}"


class SmsAlertLog(models.Model):
    class RecipientType(models.TextChoices):
        RESPONDER = "RESPONDER", "Responder"
        GUIDE = "GUIDE", "Guide"

    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        SIMULATED = "SIMULATED", "Simulated"
        DELIVERED = "DELIVERED", "Delivered"
        FAILED = "FAILED", "Failed"
        SUPPRESSED = "SUPPRESSED", "Suppressed"

    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE,
        related_name="sms_logs",
    )
    recipient_type = models.CharField(
        max_length=20,
        choices=RecipientType.choices,
        default=RecipientType.RESPONDER,
    )
    recipient_name = models.CharField(max_length=100)
    recipient_phone = models.CharField(max_length=20)
    message_body = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SIMULATED,
        db_index=True,
    )
    at_message_id = models.CharField(max_length=100, blank=True, db_index=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.incident.ticket_code} -> {self.recipient_phone} ({self.status})"
