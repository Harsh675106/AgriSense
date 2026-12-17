# AgriSense AI Irrigation Advisor

AgriSense is a full-stack agricultural intelligence platform for selecting field boundaries, classifying crops, assessing moisture stress, and monitoring weather-driven irrigation conditions. The project combines a FastAPI backend with PostgreSQL + PostGIS, a React + TypeScript frontend, and satellite-based analytics workflows designed around the farmer’s field polygon.

This repository is no longer a simple Phase 1 prototype. It contains the current application flow for:

- user authentication and protected access
- field drawing and geometry validation
- spatial persistence in PostGIS
- crop identification from satellite crop cycles and official district statistics, confirmed by the farmer
- growth stage from the PAU crop calendar adjusted for temperature (growing degree days)
- crop water stress compared with the field's own past years
- FAO-56 irrigation advice from a root-zone water balance
- weather intelligence and agronomic forecasting

Coverage: fields in Punjab, India. Fields elsewhere are refused with a clear message.
- field history and dashboard navigation

---

## Project status

The app currently implements a multi-stage agricultural workflow:

1. Area Selection
   - user registers or logs in
   - user selects a location or draws a field polygon on a map
   - geometry is validated and saved to the database

2. Crop & Growth Stage
   - cleaned Sentinel-2 series (Cloud Score+ and SCL masks, same-day tiles merged, haze dips flagged) split into crop cycles
   - crop probability = district crop share (DES/UPAg) x satellite evidence; the farmer confirms crop and sowing date
   - growth stage from the PAU stage table at temperature-adjusted days since sowing, plus the FAO-56 stage

3. Water & Irrigation
   - water stress: NDMI percentile against the same weeks in earlier years (US Drought Monitor classes), VCI/TCI/VHI,
     and root-zone depletion once the last irrigation is known
   - FAO-56 water balance (Kc x ET0, soil water from OpenLandMap) gives the next irrigation date and amount; paddy follows PAU ponding rules

4. Weather Intelligence
   - the current field or default Punjab coordinates are used to fetch weather forecasts

5. History and Management
   - saved fields can be viewed, selected, and managed from the dashboard

---

## Architecture overview

```text
crop/
├── backend/                       # FastAPI application
│   ├── app/
│   │   ├── api/                   # Route modules: auth, fields, analysis, weather, bhoonidhi, agriculture
│   │   ├── core/                  # config, database, security, startup settings
│   │   ├── models/                # SQLAlchemy models for users, fields, analysis results
│   │   ├── schemas/               # Pydantic request/response schemas
│   │   ├── services/              # crop, moisture, weather, Bhoonidhi, GEE, validation, geocoding
│   │   ├── utils/                 # geometry helpers
│   │   └── main.py                # FastAPI app + startup checks
│   ├── data/                      # Punjab datasets (CSV/JSON) and their docs
│   ├── data_processing/           # dataset validation and data dictionary
│   ├── evaluation/                # model evaluation report
│   ├── scripts/                   # dataset builders and the one-time SQLite -> Postgres copy
│   ├── tests/                     # offline unit tests
│   ├── requirements.txt
│   └── pyrefly.toml
├── frontend/                      # Vite + React app
│   ├── src/
│   │   ├── components/            # dashboard widgets, stage navigation, weather panels
│   │   ├── layouts/               # protected dashboard layout and context
│   │   ├── pages/                 # login, register, dashboard, crop, moisture, history, weather, settings
│   │   ├── services/              # API client
│   │   └── utils/                 # analysis mapping and caching utilities
│   ├── package.json
│   ├── vite.config.ts
│   └── tsconfig.*
├── docker-compose.yml             # PostgreSQL + PostGIS container
├── pyrefly.toml                   # workspace Python config
├── README.md
├── start.md                      # quick start notes
└── backend/requirements.txt
```

---

## Technology stack

Frontend
- React 19
- TypeScript
- Vite
- React Router
- Leaflet + React-Leaflet
- Leaflet Geoman for field drawing
- Recharts for analytical charts
- Lucide icons

Backend
- FastAPI
- SQLAlchemy
- Pydantic + Pydantic Settings
- PostgreSQL 15 + PostGIS 3.3
- GeoAlchemy2
- Shapely
- JWT authentication with bcrypt
- httpx for API integrations

Data and analysis services
- Google Earth Engine integration
- Sentinel-2 and Sentinel-1 workflows
- Landsat thermal time-series retrieval
- Bhoonidhi connectivity and collection checks
- reverse geocoding via Nominatim-style metadata enrichment
- weather forecasting via Open-Meteo

---

## Core features

### Authentication and user management
- registration with email + password
- login returning a JWT access token
- protected routes for authenticated dashboard access
- user session stored in browser local storage

### Field boundary workflow
- map-based polygon drawing
- coordinate validation
- closed polygon detection
- area, perimeter, centroid, and acreage calculations
- reverse-geocoded village, district, and state metadata
- persistence of geometry into PostGIS
- unique field IDs generated per user record

### Crop and growth stage
- 8 months of Sentinel-2 for the field (10 m inward edge buffer), cleaned and smoothed
- crop cycles: green-up (sowing estimate), emergence, peak and harvest; current and previous crop
- crop type with an honest basis: district statistics only, satellite signs + statistics, or confirmed by the farmer
- growth stage and FAO-56 stage, with the evidence behind them
- canopy map of the latest clear image (dense / sparse canopy, bare soil, water)

### Water stress and irrigation
- only assessed when there is a crop canopy; harvested or bare fields are reported as such
- indicators relative to the field's own same-period history (2019 to last year)
- root-zone water balance from the farmer's last irrigation date and method
- irrigation date, net and gross depth (mm) and litres for the field; without the last irrigation date only crop water use is shown
- missing data is reported as "not available", never replaced by a default

### Weather intelligence
- forecast dashboard for current field coordinates
- current conditions, hourly forecast, daily outlook, and agronomic summary
- rain and reference evapotranspiration for the next 48/72 hours, solar, wind, atmospheric details
- missing values are shown as "—"; the model actually used (ECMWF IFS 0.25° or best match) is labelled
- weather alerts and field-aware location metadata

### Dashboard and history
- stage-based navigation across area selection, crop analysis, moisture analysis, weather, settings
- saved field list and quick selection from history
- route-protected dashboard layout with active field context

---

## Current application routes

### Frontend route structure
The frontend app is configured in the root router and includes these protected pages:

- /login
- /register
- /
- /area-selection
- /crop-analysis
- /moisture-analysis
- /history
- /weather
- /punjab (Punjab agricultural intelligence: district statistics, PAU calendar, soil, climate, data quality)
- /settings

The dashboard layout wraps all authenticated pages with a field context and stage navigation flow.

### Backend API groups

Authentication
- POST /api/auth/register
- POST /api/auth/login
- GET /api/auth/me
- POST /api/auth/change-password

Fields
- POST /api/fields/validate (also refuses fields outside Punjab)
- POST /api/fields/verify-ai
- POST /api/fields
- GET /api/fields
- GET /api/fields/{field_id}
- PUT /api/fields/{field_id}
- PATCH /api/fields/{field_id}/farm-info (confirmed crop, sowing date, irrigation method, last irrigation date)
- DELETE /api/fields/{field_id}

Analysis (each takes `{"field_id": ...}`)
- POST /api/analysis/crop
- POST /api/analysis/moisture (includes irrigation)
- POST /api/analysis/irrigation
- GET /api/analysis/current-season (Punjab cropping calendar)

Weather
- GET /api/weather/forecast

Punjab agricultural intelligence (reference data is public; field endpoints need login)
- GET /api/agriculture/datasets, /districts, /districts/{district}/overview, /crops, /crop-calendar, /crop-statistics, /soil, /weather, /data-quality
- GET /api/agriculture/fields/{field_id}/crop-prediction, /growth-stage, /anomalies, /historical-comparison, /irrigation-advisory
- Data, sources and limitations: `backend/data/README.md`; model accuracy status: `backend/data/model_evaluation_report.json` (not validated)

Bhoonidhi status
- GET /api/bhoonidhi/health

API docs
- http://localhost:8000/docs
- http://localhost:8000/redoc

---

## Data model summary

### users
Stores user identity and authentication metadata.

### fields
Stores the validated field boundary and its metadata:
- field_id
- user_id
- geometry (PostGIS polygon in EPSG:4326)
- centroid
- area_m2, area_hectares, area_acres
- perimeter_m
- latitude, longitude
- village, district, state, country, postal_code
- confirmed_crop, sowing_date, irrigation_method, last_irrigation_date, farm_info_updated_at (entered by the farmer)
- created_at, updated_at

### analysis_results
Older table for stored analysis outputs. The current analysis endpoints do not write it; results are cached in the browser for 24 hours.

---

## Local setup

### Prerequisites
- Docker Desktop or Docker Engine
- Python 3.10+
- Node.js 18+
- npm

### 1) Start PostgreSQL + PostGIS
From the project root:

```bash
docker compose up -d
```

This starts a PostgreSQL container named agrisense-db on port 5432 using the database named agrisense.

### 2) Prepare the backend
```bash
cd backend
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Then launch the API:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

On startup, the backend creates PostGIS extension and initializes database tables automatically.

### 3) Prepare the frontend
In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The React app serves at:

- http://localhost:5173/

---

## Environment variables

A backend .env file is loaded by the app through pydantic-settings. The project includes defaults in code, but production/local configuration should be kept in environment files.

### Backend settings
```ini
PROJECT_NAME="AgriSense AI Irrigation Advisor"
API_V1_STR="/api"
JWT_SECRET="replace-with-strong-secret"
ACCESS_TOKEN_EXPIRE_MINUTES=10080
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/agrisense"
CORS_ORIGINS=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000"]
GEE_PROJECT_ID="your-gee-project-id"
GEE_SERVICE_ACCOUNT_KEY_FILE="secrets/gee-service-account.json"   # or GEE_SERVICE_ACCOUNT_KEY_JSON
GEE_S2_CLOUD_SCORE_THRESHOLD=0.60
GEE_S2_MIN_VALID_COVERAGE_PCT=50
GEE_S1_MIN_VALID_COVERAGE_PCT=50
OPENAI_API_KEY="needed to save fields (AI farmland check)"
BHOONIDHI_USER_ID="your-bhoonidhi-user"
BHOONIDHI_PASSWORD="your-bhoonidhi-password"
```

### Frontend settings
```ini
VITE_API_BASE_URL=http://localhost:8000/api
```

> Notes: crop and moisture analysis depend on external satellite and remote-service configuration. If GEE or Bhoonidhi credentials are not set, those services may fail or degrade gracefully at runtime.

---

## Typical user workflow

1. Open the app at http://localhost:5173/
2. Register a new account or log in
3. Go to Area Selection
4. Use the map to search for a place or select your GPS location
5. Draw a field polygon
6. Validate the field geometry and confirm it
7. Save the field to the database
8. Select the saved field from history or active context
9. Run Crop & Growth Stage, then confirm the crop and sowing date
10. Run Water & Irrigation and enter the irrigation method and last irrigation date
11. Follow the irrigation date and amount; re-run after each irrigation or heavy rain
12. Review weather insights for that field

---

## Operational notes

### Startup checks
The backend runs startup checks for external services in app.main. These include Google Earth Engine status and Bhoonidhi connectivity diagnostics.

### Weather and geospatial service dependency
The app expects weather and satellite data sources to be reachable. In local development, the project will work with the database and UI, but analysis endpoints may require valid remote service configuration to produce full results.

### Geometry validation
Field validation includes checks for:
- coordinate structure validity
- latitude/longitude boundaries
- closed polygons
- self-intersecting or invalid polygons
- PostGIS validation
- area and perimeter calculations
- allowed agricultural extent ranges

---

## Troubleshooting

### Database connection issues
- ensure Docker is running
- run docker compose up -d
- verify that the agrisense database is reachable at localhost:5432

### Backend import or dependency issues
- activate the backend virtual environment
- reinstall dependencies from backend/requirements.txt

### Frontend not loading API calls
- confirm the frontend .env file includes the correct VITE_API_BASE_URL
- ensure the FastAPI backend is running on port 8000

### Crop or moisture analysis failures
- the field must be in Punjab, India
- verify valid GEE credentials and configured datasets
- verify Bhoonidhi access configuration if relevant
- check backend logs for external service exceptions

---

## Repository purpose

This repository is intended to serve as a working agricultural intelligence dashboard for field-level geospatial decision support. It combines mapping, validation, persistence, classification, moisture stress modeling, and weather-driven irrigation planning in one project.

The codebase is structured so each stage can be developed and expanded independently while reusing the user and field context saved in the shared PostGIS database.

---

## Development notes

This project is a monorepo with two active application layers:

- backend/ for geospatial modeling and API logic
- frontend/ for user experience and dashboard workflows

The app is designed for iterative development, where additional analysis modules can be added without rewriting the foundation field model or authentication system.
