import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .services import PlanError, plan_trip

VALID_INTERVALS = {10, 25, 50}


@require_GET
def health(_request):
    return JsonResponse({"status": "ok"})


@require_POST
def plan(request):
    """POST /api/plan  {origin, destination, departure, load_lb, interval_miles}

    departure is an ISO-8601 datetime; naive values are treated as UTC.
    """
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Request body must be JSON."}, status=400)

    origin = str(body.get("origin", "")).strip()
    destination = str(body.get("destination", "")).strip()
    if not origin or not destination:
        return JsonResponse(
            {"error": "Origin and destination are required."}, status=400)

    try:
        load_lb = float(body.get("load_lb", 0))
        interval = float(body.get("interval_miles", 25))
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "load_lb and interval_miles must be numbers."}, status=400)
    if load_lb < 0:
        return JsonResponse({"error": "Load weight cannot be negative."}, status=400)
    if interval not in VALID_INTERVALS:
        return JsonResponse(
            {"error": "interval_miles must be one of 10, 25, 50."}, status=400)

    raw_departure = str(body.get("departure", "")).strip()
    try:
        departure = (datetime.fromisoformat(raw_departure.replace("Z", "+00:00"))
                     if raw_departure else datetime.now(timezone.utc))
    except ValueError:
        return JsonResponse(
            {"error": "departure must be an ISO-8601 datetime."}, status=400)
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

    try:
        result = plan_trip(origin, destination, departure, load_lb, interval)
    except PlanError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    return JsonResponse(result)


def spa(_request, _path=""):
    """Serve the built React app for any non-API route."""
    index = Path(settings.FRONTEND_DIST) / "index.html"
    if not index.exists():
        raise Http404("Frontend not built yet. Run the frontend build first.")
    return FileResponse(index.open("rb"), content_type="text/html")
