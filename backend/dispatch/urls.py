from django.urls import path
from .views import (
    FleetOverviewView,
    IncidentListCreateView,
    IncidentStatusUpdateView,
    health_check,
)

urlpatterns = [
    path("health/", health_check, name="api-health"),
    path("incidents/", IncidentListCreateView.as_view(), name="api-incidents"),
    path("incidents/<int:pk>/status/", IncidentStatusUpdateView.as_view(), name="api-incident-status"),
    path("fleet/", FleetOverviewView.as_view(), name="api-fleet"),
]
