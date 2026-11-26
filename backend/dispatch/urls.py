from django.urls import path
from .views import (
    FleetOverviewView,
    IncidentListCreateView,
    IncidentStatusUpdateView,
    UssdSimulateView,
    health_check,
    sms_delivery_webhook,
    ussd_webhook,
)

urlpatterns = [
    path("health/", health_check, name="api-health"),
    path("incidents/", IncidentListCreateView.as_view(), name="api-incidents"),
    path("incidents/<int:pk>/status/", IncidentStatusUpdateView.as_view(), name="api-incident-status"),
    path("fleet/", FleetOverviewView.as_view(), name="api-fleet"),
    path("ussd/simulate/", UssdSimulateView.as_view(), name="api-ussd-simulate"),
    path("webhooks/ussd/", ussd_webhook, name="webhook-ussd"),
    path("webhooks/sms/delivery/", sms_delivery_webhook, name="webhook-sms-delivery"),
]
