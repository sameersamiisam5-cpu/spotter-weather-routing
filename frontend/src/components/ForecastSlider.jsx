import { useEffect, useState } from "react";
import { formatShiftedEta } from "../utils/risk";

export default function ForecastSlider({
  offsetHours,
  onChange,
  departureTime,
  showHeatmap,
  onToggleHeatmap,
}) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return undefined;
    const id = setInterval(() => {
      onChange((prev) => (prev >= 48 ? 0 : prev + 1));
    }, 350);
    return () => clearInterval(id);
  }, [playing, onChange]);

  return (
    <div className="forecast-slider-bar">
      <div className="slider-header">
        <div className="slider-title-group">
          <button
            type="button"
            className="play-btn"
            onClick={() => setPlaying((p) => !p)}
            title={playing ? "Pause 48h forecast" : "Animate 48h forecast"}
          >
            {playing ? "❚❚ Pause" : "▶ Play 48h"}
          </button>
          <span className="slider-label">
            Forecast Shift: <strong>+{offsetHours}h</strong>
          </span>
          {departureTime && (
            <span className="slider-time">
              (Departs {formatShiftedEta(departureTime, offsetHours)})
            </span>
          )}
        </div>

        <button
          type="button"
          className={`heatmap-toggle ${showHeatmap ? "active" : ""}`}
          onClick={onToggleHeatmap}
        >
          {showHeatmap ? "Heatmap: ON" : "Heatmap: OFF"}
        </button>
      </div>

      <div className="slider-track-row">
        <span className="tick">0h</span>
        <input
          type="range"
          min={0}
          max={48}
          step={1}
          value={offsetHours}
          onChange={(e) => {
            setPlaying(false);
            onChange(Number(e.target.value));
          }}
          aria-label="0 to 48 hour weather forecast slider"
        />
        <span className="tick">+48h</span>
      </div>
    </div>
  );
}
