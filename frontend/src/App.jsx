import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet.heat";

const RISK_COLORS = ["#22c55e", "#eab308", "#f97316", "#ef4444", "#7f1d1d"];
const RISK_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"];
const ROUTE_COLORS = ["#2563eb", "#7c3aed", "#0e7490"];

// Origin/destination pins as pure CSS divIcons. Leaflet's default marker
// loads marker-icon.png by relative path, which Vite does not bundle, so
// it 404s in production and shows a broken-image icon on the map.
function endpointIcon(label, color) {
  return L.divIcon({
    className: "endpoint-pin-wrap",
    html: `<div class="endpoint-pin" style="background:${color}"><span>${label}</span></div>`,
    iconSize: [30, 38],
    iconAnchor: [15, 36],
    popupAnchor: [0, -34],
  });
}
const ORIGIN_ICON = endpointIcon("A", "#16a34a");
const DESTINATION_ICON = endpointIcon("B", "#dc2626");

function localInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: "short", hour: "numeric", minute: "2-digit",
    month: "short", day: "numeric",
  });
}

function fmtShortTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: "short", hour: "numeric", minute: "2-digit",
  });
}

function fmtOffset(hours) {
  if (hours === 0) return "Planned";
  return hours > 0 ? `+${hours}h` : `${hours}h`;
}

function departureScore(opt) {
  return (
    opt.average_risk +
    (opt.severe_miles + 2 * opt.no_travel_miles) / 100
  );
}

export default function App() {
  const [form, setForm] = useState({
    origin: "Chicago, IL",
    destination: "St. Louis, MO",
    departure: localInputValue(new Date(Date.now() + 60 * 60 * 1000)),
    load_lb: 35000,
    interval_miles: 25,
  });
  const [plan, setPlan] = useState(null);
  const [selected, setSelected] = useState(0);
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showHeat, setShowHeat] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const mapRef = useRef(null);
  const layersRef = useRef(null);
  const heatRef = useRef(null);

  // ------------------------------------------------------------ map setup
  useEffect(() => {
    const map = L.map("map", {
      zoomControl: true,
      // Google-Maps-like smooth, fractional zoom instead of Leaflet's
      // default whole-level steps (zoomSnap: 1), which feel glitchy.
      zoomSnap: 0,
      zoomDelta: 0.5,
      wheelPxPerZoomLevel: 90,
      zoomAnimation: true,
      fadeAnimation: true,
      markerZoomAnimation: true,
      // Canvas renderer keeps routes/checkpoints fluid while zooming.
      preferCanvas: true,
      minZoom: 3,
      maxZoom: 18,
      worldCopyJump: true,
      maxBoundsViscosity: 0.6,
      scrollWheelZoom: true,
      doubleClickZoom: true,
      touchZoom: true,
      inertia: true,
    }).setView([39.5, -98.35], 5);
    // Standard OpenStreetMap tiles: free, no API key required.
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
      // Keep a wide tile buffer and only fetch tiles once the zoom
      // settles, so tiles do not flicker mid-animation.
      keepBuffer: 4,
      updateWhenZooming: false,
      updateWhenIdle: true,
    }).addTo(map);
    mapRef.current = map;
    layersRef.current = L.layerGroup().addTo(map);
    // The flex layout can settle after mount (and on rotation/resize);
    // keep Leaflet's size in sync so panning/zooming stays aligned.
    const container = map.getContainer();
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(container);
    return () => {
      observer.disconnect();
      map.remove();
    };
  }, []);

  // ------------------------------------------------------- draw plan data
  useEffect(() => {
    if (!plan || !mapRef.current) return;
    const layers = layersRef.current;
    layers.clearLayers();

    plan.routes.forEach((route) => {
      const isSelected = route.id === selected;
      const line = L.polyline(route.geometry, {
        color: ROUTE_COLORS[route.id % ROUTE_COLORS.length],
        weight: isSelected ? 6 : 3,
        opacity: isSelected ? 0.95 : 0.45,
      }).addTo(layers);
      line.on("click", () => setSelected(route.id));
      line.bindTooltip(
        `Route ${route.id + 1}${route.recommended ? " (recommended)" : ""} — ` +
        `${route.summary.distance_miles} mi, ${route.summary.duration_hours} h`
      );
      route.checkpoints.forEach((cp) => {
        L.circleMarker([cp.lat, cp.lon], {
          radius: isSelected ? 7 : 4,
          color: "#ffffff",
          weight: 1,
          fillColor: RISK_COLORS[cp.risk_level],
          fillOpacity: isSelected ? 0.95 : 0.55,
        })
          .addTo(layers)
          .bindPopup(
            `<b>Route ${route.id + 1} · mile ${cp.distance_miles}</b><br/>` +
            `ETA: ${fmtTime(cp.eta)}<br/>` +
            `Risk: <b style="color:${RISK_COLORS[cp.risk_level]}">${cp.risk_name}</b>` +
            ` (main factor: ${cp.dominant_factor})<br/>` +
            `Wind: ${cp.wind_mph} mph · Rain: ${cp.rain_in_hr} in/hr · ` +
            `Snow: ${cp.snow_in_hr} in/hr`
          );
      });
    });

    const { origin, destination } = plan;
    L.marker([origin.lat, origin.lon], { icon: ORIGIN_ICON, zIndexOffset: 1000 })
      .addTo(layers)
      .bindPopup(`<b>Origin</b><br/>${origin.name}`);
    L.marker([destination.lat, destination.lon],
             { icon: DESTINATION_ICON, zIndexOffset: 1000 })
      .addTo(layers)
      .bindPopup(`<b>Destination</b><br/>${destination.name}`);

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan, selected]);

  // Fit the view only when a NEW plan arrives, so all three routes are
  // clearly visible. Selecting a route card or toggling the heatmap must
  // not yank the zoom around.
  useEffect(() => {
    if (!plan || !mapRef.current) return;
    const bounds = plan.routes.flatMap((route) => route.geometry);
    if (bounds.length) {
      mapRef.current.fitBounds(bounds, {
        padding: [40, 40],
        animate: true,
        duration: 0.6,
      });
    }
  }, [plan]);

  // Heat layer: created/removed on toggle, data swapped on slider scrub.
  // A smaller radius/blur keeps its canvas redraw cheap during zoom.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!plan || !showHeat) {
      if (heatRef.current) {
        map.removeLayer(heatRef.current);
        heatRef.current = null;
      }
      return;
    }
    const frame = plan.heatmap.hours[hour];
    if (!frame) return;
    const points = frame.map(([lat, lon, i]) => [lat, lon, i]);
    if (heatRef.current) {
      heatRef.current.setLatLngs(points);
    } else {
      heatRef.current = L.heatLayer(points, {
        radius: 30, blur: 20, maxZoom: 12, minOpacity: 0.35,
        gradient: { 0.2: "#22c55e", 0.45: "#eab308", 0.65: "#f97316",
                    0.85: "#ef4444", 1.0: "#7f1d1d" },
      }).addTo(map);
    }
  }, [plan, showHeat, hour]);

  useEffect(() => {
    if (!playing) return undefined;
    const timer = setInterval(() => setHour((h) => (h + 1) % 49), 350);
    return () => clearInterval(timer);
  }, [playing]);

  async function submit(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          departure: new Date(form.departure).toISOString(),
          load_lb: Number(form.load_lb),
          interval_miles: Number(form.interval_miles),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Planning failed.");
      setPlan(data);
      setSelected(data.recommended_route_id);
      setHour(0);
      // On phones the map sits below the form; bring the routes into
      // view so the result is obvious without hunting for it.
      if (window.matchMedia("(max-width: 820px)").matches) {
        document.querySelector(".map-wrap")
          ?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const sliderTime = useMemo(() => {
    if (!plan) return "";
    const when = new Date(new Date(plan.departure).getTime() + hour * 3600_000);
    return fmtTime(when.toISOString());
  }, [plan, hour]);

  const selectedRoute = useMemo(() => {
    if (!plan) return null;
    return plan.routes.find((r) => r.id === selected) || plan.routes[0] || null;
  }, [plan, selected]);

  const maxDepartureScore = useMemo(() => {
    if (!plan?.departure_options?.length) return 1;
    return Math.max(0.5, ...plan.departure_options.map(departureScore));
  }, [plan]);

  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  return (
    <div className="layout">
      <aside className="panel">
        <header>
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
                   stroke="#fff" strokeWidth="2.4" strokeLinecap="round"
                   strokeLinejoin="round">
                <circle cx="5" cy="19" r="2.4" fill="#fff" stroke="none" />
                <path d="M7 17.5C11 13 13 11 19 5" strokeDasharray="3.5 3.5" />
                <path d="M15.5 4.5H20V9" />
              </svg>
            </span>
            Fleet Routing
          </div>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Compare routes by forecast weather risk, load weight and travel
             time, then take the safest one.</p>
        </header>

        <form onSubmit={submit}>
          <label>Origin
            <input value={form.origin} onChange={set("origin")} required
                   placeholder="City, state or address" />
          </label>
          <label>Destination
            <input value={form.destination} onChange={set("destination")} required
                   placeholder="City, state or address" />
          </label>
          <div className="row">
            <label>Departure
              <input type="datetime-local" value={form.departure}
                     onChange={set("departure")} required />
            </label>
            <label>Load weight (lb)
              <input type="number" min="0" step="500" value={form.load_lb}
                     onChange={set("load_lb")} required />
            </label>
          </div>
          <label>Weather checkpoint every
            <select value={form.interval_miles} onChange={set("interval_miles")}>
              <option value={10}>10 miles</option>
              <option value={25}>25 miles</option>
              <option value={50}>50 miles</option>
            </select>
          </label>
          <button type="submit" disabled={loading}>
            {loading ? "Checking routes & weather…" : "Plan safest route"}
          </button>
          {error && <p className="error">{error}</p>}
        </form>

        {plan && (
          <>
            <section className="routes">
              <h2>Route options</h2>
              {plan.recommendation_reason && (
                <div className="reason-box" role="note"
                     aria-label="Recommendation rationale">
                  <strong>Why this route:</strong> {plan.recommendation_reason}
                </div>
              )}
              {plan.routes.map((route) => (
                <button key={route.id} type="button"
                        aria-pressed={route.id === selected}
                        className={`route-card ${route.id === selected ? "active" : ""}`}
                        onClick={() => setSelected(route.id)}>
                  <div className="route-head">
                    <span className="swatch"
                          style={{ background: ROUTE_COLORS[route.id % 3] }} />
                    <strong>Route {route.id + 1}</strong>
                    {route.recommended && <span className="badge">Recommended</span>}
                  </div>
                  <div className="stat-grid">
                    <div>
                      <span className="stat-label">Distance</span>
                      <span className="stat-value">
                        {route.summary.distance_miles} <small>mi</small>
                      </span>
                    </div>
                    <div>
                      <span className="stat-label">Drive time</span>
                      <span className="stat-value">
                        {route.summary.duration_hours} <small>h</small>
                      </span>
                    </div>
                    <div>
                      <span className="stat-label">Arrival</span>
                      <span className="stat-value">{fmtTime(route.arrival)}</span>
                    </div>
                    <div>
                      <span className="stat-label">Worst risk</span>
                      <span className="stat-value"
                            style={{ color: RISK_COLORS[route.summary.worst_level] }}>
                        {RISK_NAMES[route.summary.worst_level]}
                      </span>
                    </div>
                  </div>
                  <div className="risk-bar" title="Miles by risk level">
                    {route.summary.miles_by_level.map((miles, level) => (
                      miles > 0 && (
                        <span key={level}
                              style={{
                                background: RISK_COLORS[level],
                                width: `${(miles / route.summary.distance_miles) * 100}%`,
                              }}
                              title={`${RISK_NAMES[level]}: ${miles} mi`} />
                      )
                    ))}
                  </div>
                  <div className="route-meta">
                    <span>Severe <b>{route.summary.severe_miles} mi</b></span>
                    <span>No Travel <b>{route.summary.no_travel_miles} mi</b></span>
                    <span>High <b>{route.summary.high_miles} mi</b></span>
                    <span>Avg risk <b>{route.summary.average_risk}</b></span>
                  </div>
                  <div className="route-peak">
                    <span>
                      Peak wind {route.summary.peak_wind_mph} mph · rain{" "}
                      {route.summary.peak_rain_in_hr} · snow{" "}
                      {route.summary.peak_snow_in_hr}
                    </span>
                    {route.summary.worst_level >= 2 && route.summary.worst_checkpoint && (
                      <span className="route-worst"
                            style={{ color: RISK_COLORS[route.summary.worst_level] }}>
                        {" "}· Worst: mile {route.summary.worst_checkpoint.distance_miles}
                        {route.summary.worst_checkpoint.dominant_factor
                          ? ` (${route.summary.worst_checkpoint.dominant_factor})`
                          : ""}
                      </span>
                    )}
                  </div>
                </button>
              ))}
              <p className="hint">
                Recommendation order: fewest Severe/No-Travel miles, then fewest
                High miles, lowest average risk, then shortest travel time.
                Click any checkpoint on the map for its ETA weather.
              </p>
            </section>

            {Array.isArray(plan.departure_options) && plan.departure_options.length > 0 && (
              <section className="departure-window" aria-label="Best departure window">
                <h2>Best departure window</h2>
                <p className="section-note">
                  Reuses the fetched forecast (no extra API call). Select an
                  alternate time to copy it into the departure input.
                </p>
                <div className="dep-list">
                  {plan.departure_options.map((opt) => {
                    const isBest = opt.offset_hours === plan.best_departure_offset_hours;
                    const isCurrent = opt.offset_hours === 0;
                    const optInput = localInputValue(new Date(opt.departure));
                    const isSelectedInput = !isCurrent && form.departure === optInput;
                    const score = departureScore(opt);
                    const widthPct = score === 0
                      ? 8
                      : Math.max(8, Math.min(100, (score / maxDepartureScore) * 100));
                    const title =
                      `Best route: Route ${opt.best_route_id + 1} · ` +
                      `Avg risk ${opt.average_risk} · ` +
                      `Severe ${opt.severe_miles} mi · ` +
                      `No Travel ${opt.no_travel_miles} mi · ` +
                      `High ${opt.high_miles} mi`;

                    const rowContent = (
                      <>
                        <span className="dep-time">
                          <strong>{fmtOffset(opt.offset_hours)}</strong>
                          <span>{fmtShortTime(opt.departure)}</span>
                        </span>
                        <span className="dep-bar-track" aria-hidden="true">
                          <span className="dep-bar-fill"
                                style={{
                                  width: `${widthPct}%`,
                                  background: RISK_COLORS[opt.worst_level],
                                }} />
                        </span>
                        <span className="dep-risk"
                              style={{ color: RISK_COLORS[opt.worst_level] }}>
                          {RISK_NAMES[opt.worst_level]}
                        </span>
                        {isBest && <span className="dep-best">Best</span>}
                      </>
                    );

                    if (isCurrent) {
                      return (
                        <div key={opt.offset_hours}
                             className={`dep-row dep-current ${isBest ? "is-best" : ""}`}
                             title={title}
                             aria-label={`Current departure ${fmtShortTime(opt.departure)}, worst risk ${RISK_NAMES[opt.worst_level]}${isBest ? ", best window" : ""}`}>
                          {rowContent}
                        </div>
                      );
                    }

                    return (
                      <button key={opt.offset_hours}
                              type="button"
                              className={`dep-row dep-btn ${isBest ? "is-best" : ""} ${isSelectedInput ? "is-picked" : ""}`}
                              title={title}
                              aria-pressed={isSelectedInput}
                              aria-label={`Set departure to ${fmtOffset(opt.offset_hours)} (${fmtShortTime(opt.departure)}), worst risk ${RISK_NAMES[opt.worst_level]}${isBest ? ", best window" : ""}`}
                              onClick={() => setForm((prev) => ({
                                ...prev,
                                departure: optInput,
                              }))}>
                        {rowContent}
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {selectedRoute && selectedRoute.checkpoints.length > 0 && (
              <section className="timeline-section">
                <h2>Checkpoint timeline · Route {selectedRoute.id + 1}</h2>
                <div className="timeline-wrap" role="region"
                     aria-label={`Checkpoint timeline for Route ${selectedRoute.id + 1}`}
                     tabIndex={0}>
                  <table className="timeline-table">
                    <thead>
                      <tr>
                        <th scope="col">Mile</th>
                        <th scope="col">ETA</th>
                        <th scope="col">Risk</th>
                        <th scope="col">Wind<br /><span>mph</span></th>
                        <th scope="col">Rain<br /><span>in/hr</span></th>
                        <th scope="col">Snow<br /><span>in/hr</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedRoute.checkpoints.map((cp) => {
                        const rowClass = cp.risk_level >= 3
                          ? "timeline-severe"
                          : cp.risk_level === 2
                            ? "timeline-high"
                            : "";
                        return (
                          <tr key={`${selectedRoute.id}-${cp.distance_miles}-${cp.eta}`}
                              className={rowClass}>
                            <td>{cp.distance_miles}</td>
                            <td>{fmtShortTime(cp.eta)}</td>
                            <td className="risk-cell">
                              <span className="risk-cell-inner">
                                <i className="risk-dot"
                                   aria-hidden="true"
                                   style={{ background: RISK_COLORS[cp.risk_level] }} />
                                <span>{cp.risk_name}</span>
                              </span>
                            </td>
                            <td>{cp.wind_mph}</td>
                            <td>{cp.rain_in_hr}</td>
                            <td>{cp.snow_in_hr}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}

        <section className="legend">
          <h2>Weather risk</h2>
          <div className="legend-items">
            {RISK_NAMES.map((name, level) => (
              <span key={name}>
                <i style={{ background: RISK_COLORS[level] }} /> {name}
              </span>
            ))}
          </div>
        </section>

        <footer className="panel-footer">
          Routing by <a href="https://project-osrm.org" target="_blank"
                        rel="noreferrer">OSRM</a> · Weather by{" "}
          <a href="https://open-meteo.com" target="_blank"
             rel="noreferrer">Open-Meteo</a> · Geocoding by{" "}
          <a href="https://nominatim.org" target="_blank"
             rel="noreferrer">Nominatim</a>
        </footer>
      </aside>

      <main className="map-wrap">
        <div id="map" />
        {plan && (
          <div className="slider-card">
            <div className="slider-head">
              <strong>Corridor weather</strong>
              <span className="slider-time">+{hour}h · {sliderTime}</span>
              <label className="toggle">
                <input type="checkbox" checked={showHeat}
                       onChange={(e) => setShowHeat(e.target.checked)} />
                Show
              </label>
              <button type="button" onClick={() => setPlaying(!playing)}>
                {playing ? "Pause" : "Play 0–48h"}
              </button>
            </div>
            <input type="range" min="0" max="48" step="1" value={hour}
                   onChange={(e) => setHour(Number(e.target.value))} />
            <div className="slider-scale"><span>Departure</span><span>+48 hours</span></div>
          </div>
        )}
      </main>
    </div>
  );
}
