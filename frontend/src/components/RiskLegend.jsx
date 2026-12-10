import { RISK_COLORS, RISK_ORDER } from "../utils/risk";

export default function RiskLegend() {
  return (
    <div className="legend-card">
      <div className="legend-title">Weather Risk Levels</div>
      <div className="legend-items">
        {RISK_ORDER.map((level) => (
          <div key={level} className="legend-item">
            <span
              className="legend-dot"
              style={{ backgroundColor: RISK_COLORS[level] }}
            />
            <span>{level}</span>
          </div>
        ))}
      </div>
      <div className="legend-routes">
        <div className="legend-route-item">
          <span className="line-sample recommended-line" />
          <span>Recommended Route</span>
        </div>
        <div className="legend-route-item">
          <span className="line-sample alt-line" />
          <span>Alternative Routes</span>
        </div>
      </div>
    </div>
  );
}
