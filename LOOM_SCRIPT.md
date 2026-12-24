# Loom Walkthrough Script (5–10 minutes)

Record your screen with the hosted app open. Speak naturally — this is a
guide, not a word-for-word script. Aim for ~7 minutes.

## 0:00 – Intro (30s)
"Hi, I'm Zeeshan Maqsood. This is my Weather-Aware Truck Routing app for the
Spotter assessment. It's a React frontend with a Django backend. The driver
enters origin, destination, departure time and load weight, and the app
recommends the safest of three routes based on weather along the way."

## 0:30 – Live demo: plan a route (2 min)
- Keep the defaults (Chicago → St. Louis), set load to 35,000 lb,
  checkpoint interval 25 miles, click **Plan safest route**.
- Point at the map: "Three route options, each with weather checkpoints
  colour-coded from green Low to dark red No Travel."
- Point at the route cards: distance, drive time, arrival, worst risk, the
  miles-by-risk bar, and the peak wind/rain/snow line (with the worst High+
  checkpoint mile and factor). "Route 1 is marked Recommended — and right
  above the cards is a factual 'Why this route' summary built straight from
  the numbers."
- Scroll briefly to the **Checkpoint timeline** table under the route cards:
  "Every checkpoint along the selected route is listed with mile, ETA, risk
  and wind/rain/snow, with High-or-worse rows highlighted. Selecting another
  route updates the table."
- Point at the **Best departure window** section: "Using the exact same
  forecast with no extra API calls, we compare departing at -6, -3, planned, +3,
  +6 and +12 hours, flag the safest window with a Best pill, and clicking an
  alternate time copies it right into the departure input."
- Click a checkpoint marker: "Each checkpoint shows the ETA and the forecast
  at the time the truck actually arrives there — wind, rain, snow, and which
  factor drives the risk. That ETA-based sampling is the core idea: weather
  six hours into the trip is judged at arrival time, not departure time."

## 2:30 – Load weight matters (1 min)
- Change load to 45,000 lb and re-plan (or explain with the current weather
  if it is calm): "The load rules from the spec are built in — 45 to 54 mph
  wind with over 30,000 lb becomes No Travel, and 35 to 44 mph with over
  40,000 lb becomes Severe. Same weather, heavier load, higher risk."
- Switch checkpoint interval to 10 miles and re-plan briefly: "Denser
  sampling when you want more detail; route comparison is weighted by miles,
  so the ranking stays fair at any interval."

## 3:30 – Heatmap slider (1 min)
- Drag the 0–48h slider, then press **Play 0–48h**.
- "The heatmap covers the whole trip corridor for the next 48 hours from
  departure. All 49 hourly frames are precomputed on the server, so scrubbing
  is smooth — the client just swaps the heat layer. This helps a dispatcher
  decide whether delaying departure avoids a storm band."

## 4:30 – How the recommendation works (1 min)
- "Ranking follows the spec exactly: fewest Severe miles first — I weight
  No Travel miles double because they're worse than Severe — then fewest
  High miles, lowest average risk, and finally shortest travel time. Safety
  beats speed, but between two equally safe routes the faster one wins."

## 5:30 – Code tour (1.5 min)
- Show the repo structure: `backend/routing/risk.py` (pure classification),
  `recommend.py` (ordering), `services.py` (API clients + pipeline),
  `frontend/src/App.jsx` (map UI).
- "Risk and recommendation logic are pure functions with unit tests covering
  every threshold boundary — including exactly 30,000 and 40,000 pounds."
- Run or show the tests: `pytest backend/tests -q` — 9 passing.
- "APIs are all free and key-less: Nominatim for geocoding, OSRM for routes
  with alternatives, Open-Meteo for hourly weather in mph and inches.
  Weather for all checkpoints and heatmap points is fetched in batched
  requests with caching and rate-limit retry."

## 7:00 – Trade-offs & close (30s)
- "Trade-offs: public APIs are demo-grade and rate-limited, so the base URLs
  are env-configurable for self-hosted or paid tiers. Weather is sampled at
  the nearest forecast hour. Django serves the built React app, so it's one
  deployable service — Dockerfile and Render config are in the repo.
  Thanks for watching."
