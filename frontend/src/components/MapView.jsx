import { useEffect, useRef } from "react";
import L from "../leafletSetup";
import "leaflet.heat";
import {
  RISK_COLORS,
  formatShiftedEta,
  getCheckpointAtOffset,
} from "../utils/risk";

function buildCorridorHeatPoints(routes, offsetHours) {
  const points = [];
  for (const route of routes) {
    const cps = route.checkpoints || [];
    for (let i = 0; i < cps.length; i++) {
      const cp = cps[i];
      const snap = getCheckpointAtOffset(cp, offsetHours);
      // Scale 0..4 risk_score to 0.18..1.0 intensity so Low risk shows subtle cool glow
      const intensity = Math.min(1, 0.18 + (snap.risk_score / 4) * 0.82);
      points.push([cp.lat, cp.lon, intensity]);

      // Interpolate intermediate points to form a smooth corridor band
      if (i + 1 < cps.length) {
        const next = cps[i + 1];
        const nextSnap = getCheckpointAtOffset(next, offsetHours);
        const nextIntensity = Math.min(1, 0.18 + (nextSnap.risk_score / 4) * 0.82);
        const steps = 4;
        for (let s = 1; s < steps; s++) {
          const t = s / steps;
          points.push([
            cp.lat + (next.lat - cp.lat) * t,
            cp.lon + (next.lon - cp.lon) * t,
            intensity + (nextIntensity - intensity) * t,
          ]);
        }
      }
    }
  }
  return points;
}

export default function MapView({
  planData,
  selectedRouteId,
  onSelectRoute,
  forecastOffset,
  showHeatmap,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const routesLayerRef = useRef(null);
  const checkpointsLayerRef = useRef(null);
  const heatLayerRef = useRef(null);

  // 1. Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [39.5, -98.35],
      zoom: 4,
      zoomControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);

    routesLayerRef.current = L.layerGroup().addTo(map);
    checkpointsLayerRef.current = L.layerGroup().addTo(map);
    heatLayerRef.current = L.heatLayer([], {
      radius: 26,
      blur: 20,
      maxZoom: 11,
      max: 1.0,
      gradient: {
        0.15: "#22c55e",
        0.45: "#eab308",
        0.70: "#f97316",
        0.88: "#ef4444",
        1.0: "#9333ea",
      },
    }).addTo(map);

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // 2. Render route polylines & fit bounds whenever planData or selectedRouteId changes
  useEffect(() => {
    const map = mapRef.current;
    const routesLayer = routesLayerRef.current;
    if (!map || !routesLayer) return;

    routesLayer.clearLayers();
    if (!planData?.routes?.length) return;

    // Draw non-recommended/non-selected routes first so highlighted route sits on top
    const ordered = [...planData.routes].sort((a, b) => {
      const aFocus = a.id === selectedRouteId || a.recommended ? 1 : 0;
      const bFocus = b.id === selectedRouteId || b.recommended ? 1 : 0;
      return aFocus - bFocus;
    });

    const allBounds = [];
    for (const route of ordered) {
      if (!route.coordinates?.length) continue;
      allBounds.push(...route.coordinates);

      const isRecommended = route.recommended;
      const isSelected = route.id === selectedRouteId;

      if (isRecommended) {
        // Outer glow for recommended route
        L.polyline(route.coordinates, {
          color: "#06b6d4",
          weight: 9,
          opacity: 0.28,
        }).addTo(routesLayer);
      }

      const line = L.polyline(route.coordinates, {
        color: isRecommended ? "#0891b2" : isSelected ? "#3b82f6" : "#64748b",
        weight: isRecommended ? 5 : isSelected ? 4 : 3,
        opacity: isRecommended ? 0.95 : isSelected ? 0.85 : 0.55,
        dashArray: isRecommended ? null : "7 6",
      }).addTo(routesLayer);

      line.on("click", () => onSelectRoute(route.id));
      line.bindTooltip(
        `${route.name}${isRecommended ? " (Recommended)" : ""} • ${route.distance_miles} mi`,
        { sticky: true }
      );
    }

    if (allBounds.length) {
      map.fitBounds(L.latLngBounds(allBounds), { padding: [40, 40] });
    }
  }, [planData, selectedRouteId, onSelectRoute]);

  // 3. Update checkpoints & heatmap smoothly whenever planData, selectedRouteId, forecastOffset, or showHeatmap changes
  useEffect(() => {
    const cpLayer = checkpointsLayerRef.current;
    const heatLayer = heatLayerRef.current;
    if (!cpLayer || !heatLayer) return;

    cpLayer.clearLayers();
    if (!planData?.routes?.length) {
      heatLayer.setLatLngs([]);
      return;
    }

    if (showHeatmap) {
      heatLayer.setLatLngs(buildCorridorHeatPoints(planData.routes, forecastOffset));
    } else {
      heatLayer.setLatLngs([]);
    }

    for (const route of planData.routes) {
      const isFocused = route.id === selectedRouteId || route.recommended;
      for (const cp of route.checkpoints || []) {
        const snap = getCheckpointAtOffset(cp, forecastOffset);
        const color = RISK_COLORS[snap.risk_level] || "#22c55e";

        const marker = L.circleMarker([cp.lat, cp.lon], {
          radius: isFocused ? 6.5 : 4.5,
          color: "#0f172a",
          weight: isFocused ? 1.5 : 1,
          fillColor: color,
          fillOpacity: isFocused ? 0.95 : 0.65,
        }).addTo(cpLayer);

        const loadNote = snap.escalated_by_load
          ? `<div style="color:#dc2626;font-weight:600;margin-top:4px;">Escalated by load weight (Base: ${snap.base_risk_level})</div>`
          : "";

        marker.bindPopup(`
          <div style="font-family:system-ui,sans-serif;font-size:12px;min-width:190px;">
            <div style="font-weight:700;margin-bottom:4px;">
              ${route.name} • Mile ${cp.distance_miles}
            </div>
            <div><strong>ETA:</strong> ${formatShiftedEta(cp.eta, forecastOffset)}</div>
            <div><strong>Risk:</strong> <span style="color:${color};font-weight:700;">${snap.risk_level}</span></div>
            <hr style="border:none;border-top:1px solid #e2e8f0;margin:5px 0;" />
            <div>Wind: <strong>${snap.wind_mph} mph</strong></div>
            <div>Rain: <strong>${snap.rain_in_hr} in/hr</strong></div>
            <div>Snow: <strong>${snap.snow_in_hr} in/hr</strong></div>
            ${loadNote}
          </div>
        `);
      }
    }
  }, [planData, selectedRouteId, forecastOffset, showHeatmap]);

  return <div ref={containerRef} className="map-container" />;
}
