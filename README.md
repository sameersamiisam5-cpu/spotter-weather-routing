# Weather-Aware Truck Routing (Spotter AI Assessment)

A stateless full-stack **React + Django** application that helps truck drivers choose the safest, most efficient route by evaluating 3 candidate corridors against hourly weather forecasts and load-weight safety rules.

---

## Architecture

```text
Spotter-assignment/
├── backend/                  # Django + DRF (stateless, no DB, no auth)
│   ├── config/               # Django settings, URLs, WSGI
│   ├── routing/
│   │   ├── views.py          # POST /api/plan-route, GET /api/health
│   │   ├── serializers.py    # Request validation
│   │   ├── tests.py          # Unit & endpoint tests
│   │   └── services/
│   │       ├── routing_api.py   # OpenRouteService geocoding, 3 routes, 25-mi checkpoints
│   │       ├── weather_api.py   # Batched Open-Meteo 7-day hourly forecast (0–48h slider)
│   │       ├── risk.py          # Pure wind/rain/snow + load-weight override rules
│   │       └── recommend.py     # Deterministic route tie-breaking & scoring
│   └── requirements.txt
├── frontend/                 # React + Vite + Leaflet + leaflet.heat
│   └── src/
│       ├── components/
│       │   ├── RouteForm.jsx       # Origin, destination, departure time, load weight
│       │   ├── MapView.jsx         # 3 routes, color-coded checkpoints, corridor heatmap
│       │   ├── RiskLegend.jsx      # Risk & route-line legend
│       │   └── ForecastSlider.jsx  # 0–48h forecast slider + Play/Pause animation
│       └── utils/risk.js
└── render.yaml               # Render deployment blueprint for backend
```

---

## Key Design Decisions

- **Checkpoint Spacing (25 miles):** Checkpoints are interpolated every **25.0 miles** along each route's GeoJSON polyline (plus origin and destination). This provides high-resolution corridor weather sampling without excessive API overhead; a 500-mile corridor yields ~21 checkpoints per route, all fetched in a single batched Open-Meteo request.
- **Long-Haul 3-Route Fallback:** OpenRouteService's native `alternative_routes` parameter only supports routes up to ~100 km. For longer interstate hauls, `fetch_three_routes` automatically supplements with `recommended`, `shortest`, `avoid_features: ["tollways"]`, and perpendicular-waypoint corridors so 3 distinct truck routes are always returned.
- **Instant 0–48h Forecast Slider:** The backend pre-computes 49 hourly risk snapshots (`+0h` to `+48h` from each checkpoint's planned ETA) using `risk.py` as the single source of truth. Scrubbing or animating the slider updates the Leaflet heatmap (`leaflet.heat`), checkpoint markers, and route summaries in real time with zero extra network calls.
- **Stateless Design:** `DATABASES = {}` and no authentication/models, matching the assessment scope.

---

## Risk & Recommendation Rules

- **Base Risk** (worst of wind, rain, snow):
  - **Wind (mph):** `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `>=55` No Travel
  - **Rain (in/hr):** `<0.10` Low, `0.10–0.25` Moderate, `0.25–0.50` High, `0.50–1.00` Severe, `>1.00` No Travel
  - **Snow (in/hr):** `<0.5` Low, `0.5–1.0` Moderate, `1.0–2.0` High, `2.0–3.0` Severe, `>3.0` No Travel
- **Load Overrides:**
  - Wind `>= 55 mph` → **No Travel** (any load)
  - Wind `45–54 mph` AND load `> 30,000 lb` → **No Travel**
  - Wind `35–44 mph` AND load `> 40,000 lb` → **Severe**
- **Recommendation Tie-Break Order:**
  1. Fewest No Travel miles (safety guard)
  2. Fewest Severe-risk miles
  3. Fewest High-risk miles
  4. Lowest distance-weighted average risk score
  5. Shortest travel time

---

## Local Setup

### 1. API Key Needed
- **OpenRouteService** (free tier): sign up at [openrouteservice.org](https://openrouteservice.org/dev/#/signup) and copy your API key.
- **Open-Meteo** & **OpenStreetMap**: no API key required.

### 2. Backend (Django)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and set ORS_API_KEY=<your-key>

python manage.py test routing
python manage.py runserver 8000
```

### 3. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000` automatically in local development.

---

## Deployment

### Backend on Render
1. Push this repo to GitHub.
2. Create a new **Web Service** on Render (or use `render.yaml` Blueprint) pointing to `backend/`.
3. Set environment variable `ORS_API_KEY` in the Render dashboard.
4. Build command: `pip install -r requirements.txt`
5. Start command: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --timeout 60`

### Frontend on Vercel
1. Import the GitHub repo in Vercel with **Root Directory** set to `frontend`.
2. Add environment variable `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`.
3. Deploy.
