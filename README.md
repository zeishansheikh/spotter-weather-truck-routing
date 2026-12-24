# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the **safest route**
based on weather, load weight and travel time. Built for the Spotter AI
Full Stack Developer assessment.

<!-- Screenshot placeholder: add docs/screenshot.png of the map + route cards -->

## What it does

1. Enter **origin, destination, departure date/time and load weight**, and pick
   a weather-checkpoint interval (**10 / 25 / 50 miles**).
2. The backend generates **3 route options** and samples the forecast at every
   checkpoint **at the truck's estimated arrival time there** (ETAs use OSRM's
   per-segment durations, so they reflect real road speeds).
3. Each checkpoint is classified **Low / Moderate / High / Severe / No Travel**
   using the assessment's wind/rain/snow thresholds plus the load rules:
   - ≥55 mph wind → No Travel for any load
   - 45–54 mph + load > 30,000 lb → No Travel
   - 35–44 mph + load > 40,000 lb → Severe
4. Routes are ranked by the assessment's preference order: fewest Severe
   miles (No Travel miles weighted double, since they are worse than Severe),
   then fewest High miles, lowest average risk, then shortest travel time.
5. The map shows all 3 routes, colour-coded checkpoint markers (click one for
   ETA weather), route summary cards with a miles-by-risk bar and **peak
   wind/rain/snow summary** (plus the worst High+ checkpoint mile and factor),
   a plain-English **"Why this route"** explanation, a scrollable **checkpoint
   timeline table** for the selected route (High+ rows highlighted), and a
   **weather heatmap over the trip corridor with a 0–48 hour slider** (plus a
   Play button). Heatmap frames are precomputed server-side, so scrubbing the
   slider only swaps the heat layer and stays smooth.
6. A **Best departure window** section re-evaluates all 3 routes at
   departure offsets **-6h, -3h, planned time, +3h, +6h and +12h** using the same
   already-fetched forecast series (no extra API calls), marks the safest
   window with a **Best** pill, and lets you click an alternate row to copy
   that time into the departure field (without auto-submitting).

### Departure window analysis

`evaluate_departure_window()` in `backend/routing/recommend.py` keeps the
per-checkpoint `eta_offset_s` values intact when scoring offset `0h`, then
re-scores all routes across `(-6, -3, 0, 3, 6, 12)` hours using the same
Open-Meteo hourly series fetched for the trip. Each offset selects its best
route with the existing recommendation ordering; `best_departure_offset_hours`
picks the safest offset and breaks ties toward the offset closest to `0`.
Because no extra weather request is made, any hour outside the returned
forecast window clamps to the nearest available forecast hour (matching
`weather_at`).

## Architecture

```
frontend/   React (Vite) + Leaflet + leaflet.heat
backend/    Django (plain JSON views, no database needed)
  routing/
    risk.py       pure risk classification (thresholds + load rules)
    recommend.py  pure route summarisation, departure-window analysis,
                  recommendation ordering and factual rationale text
    services.py   geocoding / routing / weather clients + planning pipeline
    views.py      POST /api/plan, GET /api/health, serves the built frontend
  tests/          unit tests for risk, load rules and recommendation order
```

Django serves the built React app, so the whole demo is **one deployable
service** (see `Dockerfile`). The hosted demo runs on **Vercel**: the React
build is served statically and `api/plan.py` / `api/health.py` are thin
Python serverless wrappers that import the exact same `backend/routing/`
logic (services, risk, recommend, shared request validation), so behaviour
is identical on both hosts.

### APIs (all free, no keys required)

| Purpose | API | Notes |
|---|---|---|
| Geocoding | Nominatim (OpenStreetMap) | place name → coordinates |
| Routing | OSRM public router | `alternatives=3`; if OSRM returns fewer than 3 routes, extra options are routed via an offset corridor point so there are always 3 distinct options |
| Weather | Open-Meteo | hourly wind (requested in mph) and rain/snowfall (requested in inches; hourly totals = in/hr). All checkpoints + heatmap points are fetched in batched multi-location requests, with a 30-minute in-process cache and retry/backoff on rate limits |

## Run locally

```bash
# Backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
cp -r frontend/dist backend/frontend_dist
cd backend && ../.venv/bin/python manage.py runserver
# open http://127.0.0.1:8000
```

For frontend development with hot reload: run Django as above, then
`cd frontend && npm run dev` (Vite proxies `/api` to Django).

## Tests

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest backend/tests -q
```

Covers every risk band boundary, the three load rules (including exact
30,000 / 40,000 lb boundaries), worst-factor classification, the
recommendation ordering and its tie-breaks, departure-window selection
(including ties closest to 0 hours), factual recommendation explanations,
and peak-weather / worst-checkpoint summary aggregation (including empty
inputs).

## Deploy

- **Vercel (hosted demo)**: import this repo at vercel.com (Add New →
  Project → Import). No settings to change — `vercel.json` builds the
  frontend (`VITE_BASE=/`), serves `frontend/dist`, and deploys
  `api/plan.py` + `api/health.py` as Python functions. No environment
  variables or API keys are needed.
- **Docker (single service, Django serves everything)**:
  `docker build -t spotter-routing . && docker run -p 8000:8000 spotter-routing`

Environment variables (optional): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`,
`ALLOWED_HOSTS`, and API base URL overrides `NOMINATIM_URL`, `OSRM_URL`,
`OPEN_METEO_URL` (useful to point at self-hosted instances in production).

## Design decisions & trade-offs

- **Correctness first**: risk/recommendation logic is pure, dependency-free
  and unit-tested at every threshold boundary.
- **ETA-based weather**: a checkpoint 6 hours into the trip is judged by the
  forecast for when the truck actually arrives, not departure-time weather.
- **Miles, not counts**: route risk is weighted by the road miles each
  checkpoint represents, so changing the checkpoint interval does not distort
  the comparison.
- **Performance**: one batched weather request set per plan, server-side
  heatmap precomputation for all 49 hours, client-side slider animation.
- **Known limits**: public OSRM/Nominatim/Open-Meteo are demo-grade
  (rate-limited); production would self-host or use paid tiers via the env
  overrides above. Weather is sampled at the nearest forecast hour.
