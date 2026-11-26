from django.conf import settings
from django.db import connection
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response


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
        status=200 if db_ok else 503,
    )
