export const RISK_COLORS = {
  Low: "#22c55e",
  Moderate: "#eab308",
  High: "#f97316",
  Severe: "#ef4444",
  "No Travel": "#9333ea",
};

export const RISK_ORDER = ["Low", "Moderate", "High", "Severe", "No Travel"];

/**
 * Return the checkpoint's weather + risk snapshot for a given forecast offset (0..48 hours).
 */
export function getCheckpointAtOffset(checkpoint, offsetHours) {
  const forecast = checkpoint.hourly_forecast?.[offsetHours];
  if (forecast) {
    return forecast;
  }
  return {
    offset_hours: 0,
    wind_mph: checkpoint.wind_mph,
    rain_in_hr: checkpoint.rain_in_hr,
    snow_in_hr: checkpoint.snow_in_hr,
    risk_score: checkpoint.risk_score,
    risk_level: checkpoint.risk_level,
    base_risk_level: checkpoint.base_risk_level,
    escalated_by_load: checkpoint.escalated_by_load,
  };
}

/**
 * Recompute a route's risk summary at a given forecast offset (0..48 hours)
 * so summary cards stay synchronized with the forecast slider.
 */
export function computeRouteSummaryAtOffset(route, offsetHours) {
  if (offsetHours === 0 && route.risk_summary) {
    return route.risk_summary;
  }

  const cps = route.checkpoints || [];
  if (!cps.length) {
    return route.risk_summary;
  }

  const buckets = { 0: 0, 1: 0, 2: 0, 3: 0, 4: 0 };
  let weightedSum = 0;
  let maxScore = 0;

  for (let i = 0; i < cps.length; i++) {
    const cp = cps[i];
    const nextDist = i + 1 < cps.length ? cps[i + 1].distance_miles : route.distance_miles;
    const segMiles = Math.max(0, nextDist - cp.distance_miles);
    const snap = getCheckpointAtOffset(cp, offsetHours);
    const score = snap.risk_score ?? 0;

    buckets[score] = (buckets[score] || 0) + segMiles;
    weightedSum += segMiles * score;
    if (score > maxScore) maxScore = score;
  }

  const denom = route.distance_miles > 0 ? route.distance_miles : 1;
  return {
    no_travel_miles: Number(buckets[4].toFixed(1)),
    severe_miles: Number(buckets[3].toFixed(1)),
    high_miles: Number(buckets[2].toFixed(1)),
    moderate_miles: Number(buckets[1].toFixed(1)),
    low_miles: Number(buckets[0].toFixed(1)),
    average_risk: Number((weightedSum / denom).toFixed(2)),
    max_risk_level: RISK_ORDER[maxScore] || "Low",
  };
}

export function formatDuration(minutes) {
  const hrs = Math.floor(minutes / 60);
  const mins = Math.round(minutes % 60);
  if (hrs === 0) return `${mins}m`;
  return `${hrs}h ${mins}m`;
}

export function formatShiftedEta(isoString, offsetHours = 0) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  const shifted = new Date(date.getTime() + offsetHours * 3600 * 1000);
  return shifted.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
