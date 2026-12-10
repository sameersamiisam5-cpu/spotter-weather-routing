import { useState } from "react";

const PRESETS = [
  {
    label: "Chicago → Minneapolis",
    origin: "Chicago, IL",
    destination: "Minneapolis, MN",
    loadWeight: 42000,
  },
  {
    label: "Denver → Salt Lake City",
    origin: "Denver, CO",
    destination: "Salt Lake City, UT",
    loadWeight: 38000,
  },
  {
    label: "Dallas → Oklahoma City",
    origin: "Dallas, TX",
    destination: "Oklahoma City, OK",
    loadWeight: 32000,
  },
];

function getDefaultLocalDateTime() {
  const now = new Date();
  now.setMinutes(0, 0, 0);
  now.setHours(now.getHours() + 1);
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(
    now.getHours()
  )}:${pad(now.getMinutes())}`;
}

export default function RouteForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Minneapolis, MN");
  const [departureTime, setDepartureTime] = useState(getDefaultLocalDateTime);
  const [loadWeight, setLoadWeight] = useState(42000);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!origin.trim() || !destination.trim()) return;
    const isoDeparture = new Date(departureTime).toISOString();
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure_time: isoDeparture,
      load_weight: Number(loadWeight) || 0,
    });
  };

  const applyPreset = (preset) => {
    setOrigin(preset.origin);
    setDestination(preset.destination);
    setLoadWeight(preset.loadWeight);
  };

  return (
    <form className="route-form" onSubmit={handleSubmit}>
      <div className="preset-row">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            className="preset-chip"
            onClick={() => applyPreset(p)}
            disabled={loading}
          >
            {p.label}
          </button>
        ))}
      </div>

      <div className="form-group">
        <label htmlFor="origin">Origin</label>
        <input
          id="origin"
          type="text"
          value={origin}
          onChange={(e) => setOrigin(e.target.value)}
          placeholder="e.g. Chicago, IL"
          required
        />
      </div>

      <div className="form-group">
        <label htmlFor="destination">Destination</label>
        <input
          id="destination"
          type="text"
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          placeholder="e.g. Minneapolis, MN"
          required
        />
      </div>

      <div className="form-row">
        <div className="form-group">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            type="datetime-local"
            value={departureTime}
            onChange={(e) => setDepartureTime(e.target.value)}
            required
          />
        </div>

        <div className="form-group">
          <label htmlFor="weight">Load Weight (lb)</label>
          <input
            id="weight"
            type="number"
            min="0"
            max="200000"
            step="500"
            value={loadWeight}
            onChange={(e) => setLoadWeight(e.target.value)}
            required
          />
        </div>
      </div>

      <button type="submit" className="submit-btn" disabled={loading}>
        {loading ? "Analyzing Routes & Weather..." : "Plan Safest Route"}
      </button>
    </form>
  );
}
