"""Shared validation for POST /api/plan payloads.

Used by both the Django view (views.py) and the Vercel serverless
handler (api/plan.py) so the two entry points can never drift apart.
Pure stdlib, no Django imports.
"""
from datetime import datetime, timezone

VALID_INTERVALS = {10, 25, 50}


class PlanRequestError(ValueError):
    """Invalid plan payload; str(exc) is safe to return to the client."""


def parse_plan_request(body: dict):
    """Validate a decoded JSON body.

    Returns (origin, destination, departure, load_lb, interval_miles).
    Raises PlanRequestError with a client-facing message on bad input.
    departure is an ISO-8601 datetime; naive values are treated as UTC,
    and a missing departure defaults to now (UTC).
    """
    if not isinstance(body, dict):
        raise PlanRequestError("Request body must be a JSON object.")

    origin = str(body.get("origin", "")).strip()
    destination = str(body.get("destination", "")).strip()
    if not origin or not destination:
        raise PlanRequestError("Origin and destination are required.")

    try:
        load_lb = float(body.get("load_lb", 0))
        interval = float(body.get("interval_miles", 25))
    except (TypeError, ValueError):
        raise PlanRequestError(
            "load_lb and interval_miles must be numbers.") from None
    if load_lb < 0:
        raise PlanRequestError("Load weight cannot be negative.")
    if interval not in VALID_INTERVALS:
        raise PlanRequestError("interval_miles must be one of 10, 25, 50.")

    raw_departure = str(body.get("departure", "")).strip()
    try:
        departure = (datetime.fromisoformat(
            raw_departure.replace("Z", "+00:00"))
            if raw_departure else datetime.now(timezone.utc))
    except ValueError:
        raise PlanRequestError(
            "departure must be an ISO-8601 datetime.") from None
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

    return origin, destination, departure, load_lb, interval
