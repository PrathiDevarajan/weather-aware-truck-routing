import { useMemo, useState } from "react";
import { MapContainer, TileLayer, Polyline, CircleMarker, Popup, useMap } from "react-leaflet";
import L from "leaflet";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const riskColors = {
  "Low": "#22c55e", "Moderate": "#eab308", "High": "#f97316",
  "Severe": "#ef4444", "No Travel": "#a855f7"
};

function FitRoutes({ routes }) {
  const map = useMap();
  if (routes?.length) {
    const all = routes.flatMap(r => r.coordinates.map(([lon, lat]) => [lat, lon]));
    if (all.length) map.fitBounds(L.latLngBounds(all), { padding: [30, 30] });
  }
  return null;
}

function formatEta(value) {
  return new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

export default function App() {
  const [origin, setOrigin] = useState("Coimbatore, Tamil Nadu, India");
  const [destination, setDestination] = useState("Chennai, Tamil Nadu, India");
  const [departure, setDeparture] = useState(() => {
    const d = new Date(Date.now() + 60 * 60 * 1000);
    d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
    return d.toISOString().slice(0, 16);
  });
  const [load, setLoad] = useState("20000");
  const [interval, setInterval] = useState("25");
  const [forecastOffset, setForecastOffset] = useState(0);
  const [result, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const selectedRoute = useMemo(
    () => result?.routes?.find(r => r.id === selectedId) || result?.routes?.[0],
    [result, selectedId]
  );

  async function generateRoutes(event) {
    event.preventDefault();
    setLoading(true); setError(""); setResult(null);
    try {
      const response = await fetch(`${API_BASE}/api/plan/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin, destination,
          departure_datetime: new Date(departure).toISOString(),
          load_weight_lb: Number(load),
          checkpoint_miles: Number(interval),
          forecast_offset_hours: forecastOffset
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not generate routes.");
      setResult(data);
      setSelectedId(data.routes?.[0]?.id ?? null);
    } catch (e) {
      setError(e.message + " Check that Django is running and that the location names are valid.");
    } finally { setLoading(false); }
  }

  async function updateForecast(value) {
    const next = Number(value);
    setForecastOffset(next);
    if (!result) return;
    setLoading(true); setError("");
    try {
      const response = await fetch(`${API_BASE}/api/plan/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin, destination,
          departure_datetime: new Date(departure).toISOString(),
          load_weight_lb: Number(load),
          checkpoint_miles: Number(interval),
          forecast_offset_hours: next
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not update forecast.");
      setResult(data);
      setSelectedId(data.routes?.[0]?.id ?? null);
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-mark">RW</div>
        <div><div className="brand-name">RouteWise</div><div className="brand-sub">WEATHER-AWARE TRUCK ROUTING</div></div>
        <div className="top-status"><span className="live-dot" /> WEATHER INTELLIGENCE</div>
      </header>

      <main className="main-content">
        <section className="hero">
          <div className="eyebrow">SMART LOGISTICS PLANNING</div>
          <h1>Plan safer routes.<br/><span>Travel with confidence.</span></h1>
          <p>Compare driving routes using checkpoint-based weather forecasts, truck load limits and travel time.</p>
        </section>

        <section className="planner-card">
          <div className="section-heading"><div><span className="step-number">01</span><h2>Journey details</h2></div><span className="muted">Enter your trip information</span></div>
          <form onSubmit={generateRoutes}>
            <div className="form-grid">
              <label>ORIGIN<input value={origin} onChange={e=>setOrigin(e.target.value)} placeholder="e.g. Coimbatore, India" required /></label>
              <label>DESTINATION<input value={destination} onChange={e=>setDestination(e.target.value)} placeholder="e.g. Chennai, India" required /></label>
              <label>DEPARTURE DATE & TIME<input type="datetime-local" value={departure} onChange={e=>setDeparture(e.target.value)} required /></label>
              <label>TRUCK LOAD (LB)<input type="number" min="0" value={load} onChange={e=>setLoad(e.target.value)} required /></label>
              <label>CHECKPOINT INTERVAL<select value={interval} onChange={e=>setInterval(e.target.value)}><option value="10">Every 10 miles</option><option value="25">Every 25 miles</option><option value="50">Every 50 miles</option></select></label>
              <div className="submit-wrap"><button className="primary-button" disabled={loading}>{loading ? "ANALYZING ROUTES..." : "Generate safe routes  →"}</button></div>
            </div>
          </form>
          {error && <div className="error-box">{error}</div>}
          {result?.message && <div className="info-box">{result.message}</div>}
        </section>

        <section className="map-section">
          <div className="section-heading"><div><span className="step-number">02</span><h2>Route intelligence map</h2></div><span className="muted">Live map · Weather checkpoints</span></div>
          <div className="map-layout">
            <div className="map-frame">
              <MapContainer center={[11.0168, 76.9558]} zoom={6} scrollWheelZoom className="route-map">
                <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                {result?.routes?.map(route => (
                  <Polyline key={route.id} positions={route.coordinates.map(([lon,lat])=>[lat,lon])}
                    pathOptions={{ color: route.id === selectedRoute?.id ? "#38bdf8" : "#64748b", weight: route.id === selectedRoute?.id ? 6 : 3, opacity: route.id === selectedRoute?.id ? 0.95 : 0.45 }} />
                ))}
                {selectedRoute?.checkpoints?.map((cp,i)=>(
                  <CircleMarker key={i} center={[cp.latitude,cp.longitude]} radius={7}
                    pathOptions={{ color: riskColors[cp.risk], fillColor: riskColors[cp.risk], fillOpacity: 0.85 }}>
                    <Popup><b>{cp.risk} risk</b><br/>Distance: {cp.distance_miles} mi<br/>Wind: {cp.wind_mph} mph<br/>Rain: {cp.rain_in_hr} in/hr<br/>Snow: {cp.snow_in_hr} in/hr<br/>ETA: {formatEta(cp.eta)}</Popup>
                  </CircleMarker>
                ))}
                <FitRoutes routes={result?.routes} />
              </MapContainer>
              <div className="map-legend">{Object.entries(riskColors).map(([name,color])=><span key={name}><i style={{background:color}}/>{name}</span>)}</div>
            </div>
            <aside className="route-panel">
              <div className="panel-title">AVAILABLE ROUTES <span>{result?.routes?.length || 0}</span></div>
              {!result && <div className="empty-state">Your route comparisons will appear here after you generate a journey.</div>}
              {result?.routes?.map(route=>(
                <button className={`route-option ${selectedRoute?.id===route.id?"active":""}`} key={route.id} onClick={()=>setSelectedId(route.id)}>
                  <div className="route-option-top"><strong>{route.name}</strong>{route.recommended && <span className="recommended-tag">BEST MATCH</span>}</div>
                  <div className="route-metrics"><span>{route.distance_miles} mi</span><span>{route.duration_hours} hrs</span></div>
                  <div className="route-risk-row"><span>Severe: {route.severe_miles} mi</span><span>High: {route.high_miles} mi</span></div>
                  {route.no_travel && <div className="no-travel">Contains a NO TRAVEL checkpoint</div>}
                </button>
              ))}
            </aside>
          </div>
        </section>

        {selectedRoute && <section className="details-card">
          <div className="section-heading"><div><span className="step-number">03</span><h2>Weather & route analysis</h2></div><span className="muted">{selectedRoute.name} · ETA {formatEta(selectedRoute.eta)}</span></div>
          <div className="forecast-control">
            <div><strong>Forecast time shift</strong><span>Move weather lookup from 0 to 48 hours after planned departure.</span></div>
            <div className="slider-value">{forecastOffset}h</div>
            <input aria-label="Forecast offset hours" type="range" min="0" max="48" step="1" value={forecastOffset} onChange={e=>updateForecast(e.target.value)} />
            <div className="slider-labels"><span>Now (0h)</span><span>+48 hours</span></div>
          </div>
          <div className="checkpoint-grid">
            {selectedRoute.checkpoints.map((cp,i)=><div className="checkpoint" key={i}>
              <div className="checkpoint-head"><span>CHECKPOINT {i+1}</span><b style={{color:riskColors[cp.risk]}}>{cp.risk.toUpperCase()}</b></div>
              <strong>{cp.distance_miles} <small>miles</small></strong>
              <div className="weather-values"><span>Wind <b>{cp.wind_mph} mph</b></span><span>Rain <b>{cp.rain_in_hr} in/hr</b></span><span>Snow <b>{cp.snow_in_hr} in/hr</b></span></div>
              <small className="checkpoint-eta">{formatEta(cp.eta)}</small>
            </div>)}
          </div>
        </section>}

        <footer>ROUTEWISE · Weather-aware decision support · Data: Open-Meteo, OSRM & OpenStreetMap</footer>
      </main>
    </div>
  );
}
