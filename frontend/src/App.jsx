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

  return (
    <div className="layout">
      <main className="map-wrap">
        <div id="map" />
      </main>
    </div>
  );
}
