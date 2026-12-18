# Waypoint — weather-aware truck routing

A React map interface and Django API for comparing truck routes with forecast checkpoint risks. The UI opens with a labeled sample so the map and risk presentation are explorable before service keys are configured.

## Run locally

Requirements: Node.js 20+, Python 3.10+.

1. Start the API:
   ```powershell
   cd backend
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python manage.py runserver 8000
   ```
2. In another terminal start the UI:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
3. Open the Vite URL shown in the terminal.

## Live providers

The API geocodes with OpenStreetMap Nominatim, requests alternatives from openrouteservice, and samples hourly wind, rain, and snowfall from Open-Meteo. Set `ORS_API_KEY` in the backend environment for truck-profile routing. Without it, the API uses the public car profile as a fallback; for reliable use, configure a provider key and honor its current service limits. `DEBUG=false` and a unique `DJANGO_SECRET_KEY` should be set in a deployed environment.

Forecast requests use UTC internally. Checkpoint ETAs are route-duration estimates and forecast conditions are not a safety guarantee. Load risk follows the assessment thresholds; no-travel classifications should be treated as a reason to reassess the route.

## Risk thresholds

Wind: Moderate 25–34 mph, High 35–44, Severe 45–54, No travel 55+.
Rain: Moderate 0.10–0.24 in/hr, High 0.25–0.49, Severe 0.50–1.00, No travel above 1.00.
Snow: Moderate 0.5–0.9 in/hr, High 1.0–1.9, Severe 2.0–3.0, No travel above 3.0.
The brief flags loads over 30,000 lb for No travel at 45–54 mph and loads over 40,000 lb as Severe at 35–44 mph. A 45,000 lb load receives No travel treatment from 45 mph.

## Project layout

- `frontend/` React + Vite + Leaflet client
- `backend/` Django JSON API (`POST /api/routes/`, `GET /api/health/`)

## Deliverables

Push this folder to a GitHub repository, deploy the frontend and Django API, then record a 5–10 minute Loom walkthrough. Those services require the candidate's accounts, so this local project does not invent hosted URLs.
