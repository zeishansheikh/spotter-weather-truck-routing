import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet.heat";

const RISK_COLORS = ["#22c55e", "#eab308", "#f97316", "#ef4444", "#7f1d1d"];
const RISK_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"];
const ROUTE_COLORS = ["#2563eb", "#9333ea", "#0891b2"];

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
    const map = L.map("map", { zoomControl: true }).setView([39.5, -98.35], 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    mapRef.current = map;
    layersRef.current = L.layerGroup().addTo(map);
    return () => map.remove();
  }, []);

  // ------------------------------------------------------- draw plan data
  useEffect(() => {
    if (!plan || !mapRef.current) return;
    const map = mapRef.current;
    const layers = layersRef.current;
    layers.clearLayers();
    if (heatRef.current) {
      map.removeLayer(heatRef.current);
      heatRef.current = null;
    }

    const bounds = [];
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
      bounds.push(...route.geometry);

      route.checkpoints.forEach((cp) => {
        L.circleMarker([cp.lat, cp.lon], {
          radius: isSelected ? 7 : 4,
          color: "#111827",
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
    L.marker([origin.lat, origin.lon]).addTo(layers)
      .bindPopup(`<b>Origin</b><br/>${origin.name}`);
    L.marker([destination.lat, destination.lon]).addTo(layers)
      .bindPopup(`<b>Destination</b><br/>${destination.name}`);

    if (showHeat && plan.heatmap.hours[hour]) {
      heatRef.current = L.heatLayer(
        plan.heatmap.hours[hour].map(([lat, lon, intensity]) => [lat, lon, intensity]),
        {
          radius: 42, blur: 28, maxZoom: 10, minOpacity: 0.35,
          gradient: { 0.2: "#22c55e", 0.45: "#eab308", 0.65: "#f97316",
                      0.85: "#ef4444", 1.0: "#7f1d1d" },
        }
      ).addTo(map);
    }
    if (bounds.length) map.fitBounds(bounds, { padding: [30, 30] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan, selected, showHeat]);

  // Heat slider: update only the heat layer so scrubbing stays smooth.
  useEffect(() => {
    if (!plan || !mapRef.current || !showHeat) return;
    const frame = plan.heatmap.hours[hour];
    if (!frame) return;
    if (heatRef.current) {
      heatRef.current.setLatLngs(frame.map(([lat, lon, i]) => [lat, lon, i]));
    }
  }, [hour, plan, showHeat]);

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

  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  return (
    <div className="layout">
      <aside className="panel">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Pick the safest route for your load, weather and travel time.</p>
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
          <section className="routes">
            <h2>Route options</h2>
            {plan.routes.map((route) => (
              <button key={route.id} type="button"
                      className={`route-card ${route.id === selected ? "active" : ""}`}
                      onClick={() => setSelected(route.id)}>
                <div className="route-head">
                  <span className="swatch"
                        style={{ background: ROUTE_COLORS[route.id % 3] }} />
                  <strong>Route {route.id + 1}</strong>
                  {route.recommended && <span className="badge">Recommended</span>}
                  <span className="worst"
                        style={{ color: RISK_COLORS[route.summary.worst_level] }}>
                    Worst: {RISK_NAMES[route.summary.worst_level]}
                  </span>
                </div>
                <div className="route-stats">
                  <span>{route.summary.distance_miles} mi</span>
                  <span>{route.summary.duration_hours} h drive</span>
                  <span>Arrives {fmtTime(route.arrival)}</span>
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
                <div className="route-stats small">
                  <span>Severe {route.summary.severe_miles} mi</span>
                  <span>No Travel {route.summary.no_travel_miles} mi</span>
                  <span>High {route.summary.high_miles} mi</span>
                  <span>Avg risk {route.summary.average_risk}</span>
                </div>
              </button>
            ))}
            <p className="hint">
              Recommendation order: fewest Severe/No-Travel miles, then fewest
              High miles, lowest average risk, then shortest travel time.
              Click any checkpoint on the map for its ETA weather.
            </p>
          </section>
        )}

        <section className="legend">
          <h2>Weather risk</h2>
          {RISK_NAMES.map((name, level) => (
            <span key={name}>
              <i style={{ background: RISK_COLORS[level] }} /> {name}
            </span>
          ))}
        </section>
      </aside>

      <main className="map-wrap">
        <div id="map" />
        {plan && (
          <div className="slider-card">
            <div className="slider-head">
              <strong>Corridor weather heatmap</strong>
              <span>+{hour}h · {sliderTime}</span>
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
