import json
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .plan_request import PlanRequestError, parse_plan_request
from .services import PlanError, plan_trip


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

    try:
        origin, destination, departure, load_lb, interval = \
            parse_plan_request(body)
    except PlanRequestError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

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
