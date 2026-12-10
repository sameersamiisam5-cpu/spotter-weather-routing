import { useCallback, useState } from "react";
import ForecastSlider from "./components/ForecastSlider";
import MapView from "./components/MapView";
import RiskLegend from "./components/RiskLegend";
import RouteForm from "./components/RouteForm";
import {
  RISK_COLORS,
  computeRouteSummaryAtOffset,
  formatDuration,
} from "./utils/risk";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export default function App() {
  const [planData, setPlanData] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [forecastOffset, setForecastOffset] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handlePlanRoute = useCallback(async (payload) => {
    setLoading(true);
    setError("");
    try {
      const resp = await fetch(`${API_BASE}/api/plan-route`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || `Request failed (${resp.status})`);
      }
      setPlanData(data);
      setSelectedRouteId(data.recommended_route_id);
      setForecastOffset(0);
    } catch (err) {
      setError(err.message || "Failed to plan route.");
    } finally {
      setLoading(false);
    }
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <header className="brand-header">
          <div className="brand-badge">SPOTTER AI</div>
          <h1>Weather-Aware Truck Routing</h1>
          <p>
            Evaluates 3 corridors every 25 miles against wind, rain, snow, and
            load-weight rules.
          </p>
        </header>

        <RouteForm onSubmit={handlePlanRoute} loading={loading} />

        {error && <div className="error-banner">{error}</div>}

        {planData && (
          <section className="results-section">
            <div className="recommendation-banner">
              <div className="rec-label">Recommended Decision</div>
              <div className="rec-text">{planData.recommendation_reason}</div>
            </div>

            <div className="route-cards">
              {planData.routes.map((route) => {
                const summary = computeRouteSummaryAtOffset(
                  route,
                  forecastOffset
                );
                const isSelected = route.id === selectedRouteId;
                const riskColor =
                  RISK_COLORS[summary.max_risk_level] || "#22c55e";

                return (
                  <button
                    key={route.id}
                    type="button"
                    className={`route-card ${
                      route.recommended ? "recommended" : ""
                    } ${isSelected ? "selected" : ""}`}
                    onClick={() => setSelectedRouteId(route.id)}
                  >
                    <div className="route-card-top">
                      <span className="route-name">
                        {route.name}
                        {route.recommended && (
                          <span className="rec-pill">Recommended</span>
                        )}
                      </span>
                      <span
                        className="risk-pill"
                        style={{
                          backgroundColor: `${riskColor}22`,
                          color: riskColor,
                          borderColor: riskColor,
                        }}
                      >
                        Max: {summary.max_risk_level}
                      </span>
                    </div>

                    <div className="route-metrics">
                      <span>{route.distance_miles} mi</span>
                      <span>•</span>
                      <span>{formatDuration(route.duration_minutes)}</span>
                      <span>•</span>
                      <span>Avg Risk: {summary.average_risk}</span>
                    </div>

                    <div className="route-breakdown">
                      {summary.no_travel_miles > 0 && (
                        <span className="tag-notravel">
                          No Travel: {summary.no_travel_miles} mi
                        </span>
                      )}
                      <span>Severe: {summary.severe_miles} mi</span>
                      <span>High: {summary.high_miles} mi</span>
                      <span>Mod: {summary.moderate_miles} mi</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        <RiskLegend />
      </aside>

      <main className="map-stage">
        <MapView
          planData={planData}
          selectedRouteId={selectedRouteId}
          onSelectRoute={setSelectedRouteId}
          forecastOffset={forecastOffset}
          showHeatmap={showHeatmap}
        />

        {planData && (
          <ForecastSlider
            offsetHours={forecastOffset}
            onChange={setForecastOffset}
            departureTime={planData.departure_time}
            showHeatmap={showHeatmap}
            onToggleHeatmap={() => setShowHeatmap((v) => !v)}
          />
        )}
      </main>
    </div>
  );
}
