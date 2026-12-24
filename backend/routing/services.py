"""External API clients and the trip-planning pipeline.

Free, key-less APIs (verified live before building on them):
  - Nominatim (OpenStreetMap) for geocoding place names
  - OSRM public router for driving routes incl. alternatives
  - Open-Meteo for hourly weather forecasts (wind mph, rain/snow inch/hr)

Weather is fetched in ONE batched Open-Meteo request for every checkpoint
and heatmap grid point (the API accepts comma-separated coordinate lists),
which keeps a full 3-route plan to a handful of HTTP calls.
"""
import math
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from .recommend import recommend, summarise
from .risk import LEVEL_NAMES, classify

USER_AGENT = "spotter-weather-truck-routing/1.0 (assessment demo)"
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org/route/v1/driving")
OPEN_METEO_URL = os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
MILE_M = 1609.344


class PlanError(Exception):
    """User-facing planning failure (bad place name, no route, API down)."""


# ---------------------------------------------------------------- geocoding
_GEOCODE_CACHE: dict = {}


def geocode(place: str) -> dict:
    key = place.strip().lower()
    if key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[key]
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": place, "format": "json", "limit": 1},
            headers={"User-Agent": USER_AGENT}, timeout=15)
        resp.raise_for_status()
        results = resp.json()
    except requests.RequestException as exc:
        raise PlanError(f"Geocoding service unavailable: {exc}") from exc
    if not results:
        raise PlanError(f"Could not find a place matching '{place}'.")
    hit = results[0]
    result = {"name": hit["display_name"], "lat": float(hit["lat"]),
              "lon": float(hit["lon"])}
    _GEOCODE_CACHE[key] = result
    return result


