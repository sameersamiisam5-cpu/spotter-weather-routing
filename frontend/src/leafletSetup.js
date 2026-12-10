import L from "leaflet";
import "leaflet/dist/leaflet.css";

// Expose L globally before leaflet.heat loads (required for Vite ESM bundling)
window.L = L;

export default L;
