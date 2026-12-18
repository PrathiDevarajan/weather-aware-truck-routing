import math
from datetime import datetime, timedelta, timezone as dt_timezone

import requests
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
GEOCODE_URL = "https://nominatim.openstreetmap.org/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
HEADERS = {"User-Agent": "WeatherAwareTruckRoutingAssessment/1.0 (development)"}

RISK_SCORE = {"Low": 1, "Moderate": 2, "High": 3, "Severe": 4, "No Travel": 5}


def geocode(place):
    response = requests.get(
        GEOCODE_URL, params={"q": place, "format": "jsonv2", "limit": 1},
        headers=HEADERS, timeout=20
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Could not find location: {place}")
    return float(results[0]["lon"]), float(results[0]["lat"])


def haversine_miles(a, b):
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 3958.7613 * 2 * math.asin(math.sqrt(h))


def route_checkpoints(coords, interval_miles):
    if len(coords) < 2:
        return []
    checkpoints = []
    travelled = 0.0
    next_mark = float(interval_miles)
    previous = coords[0]
    for current in coords[1:]:
        segment = haversine_miles(previous, current)
        while travelled + segment >= next_mark:
            fraction = (next_mark - travelled) / segment if segment else 0
            point = [
                previous[0] + (current[0] - previous[0]) * fraction,
                previous[1] + (current[1] - previous[1]) * fraction,
            ]
            checkpoints.append((point, next_mark))
            next_mark += interval_miles
        travelled += segment
        previous = current
    if not checkpoints or checkpoints[-1][1] < travelled - 1:
        checkpoints.append((coords[-1], travelled))
    return checkpoints


def classify_weather(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    # Exact boundary handling follows the assessment PDF:
    # rain > 1.00 and snow > 3.0 are No Travel; exactly 1.00 / 3.0 are Severe.
    if wind_mph < 25:
        wind = "Low"
    elif wind_mph < 35:
        wind = "Moderate"
    elif wind_mph < 45:
        wind = "High"
    elif wind_mph < 55:
        wind = "Severe"
    else:
        wind = "No Travel"

    if rain_in_hr < 0.10:
        rain = "Low"
    elif rain_in_hr < 0.25:
        rain = "Moderate"
    elif rain_in_hr < 0.50:
        rain = "High"
    elif rain_in_hr <= 1.00:
        rain = "Severe"
    else:
        rain = "No Travel"

    if snow_in_hr < 0.5:
        snow = "Low"
    elif snow_in_hr < 1.0:
        snow = "Moderate"
    elif snow_in_hr < 2.0:
        snow = "High"
    elif snow_in_hr <= 3.0:
        snow = "Severe"
    else:
        snow = "No Travel"

    # Apply the load-specific wind rules from the assessment.
    if wind_mph >= 55:
        wind = "No Travel"
    elif 45 <= wind_mph < 55 and load_lb > 30000:
        wind = "No Travel"
    elif 35 <= wind_mph < 45 and load_lb > 40000:
        wind = "Severe"

    levels = [wind, rain, snow]
    risk = max(levels, key=lambda x: RISK_SCORE[x])
    return risk, {"wind": wind, "rain": rain, "snow": snow}


def get_weather(lat, lon, target_time):
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "wind_speed_10m,precipitation,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "snowfall_unit": "inch",
        "timezone": "UTC",
        "forecast_days": 7,
    }
    response = requests.get(WEATHER_URL, params=params, timeout=25)
    response.raise_for_status()
    data = response.json()
    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        raise ValueError("Weather provider returned no hourly forecast.")
    target = target_time.astimezone(dt_timezone.utc).replace(minute=0, second=0, microsecond=0)
    target_key = target.strftime("%Y-%m-%dT%H:%M")
    if target_key in times:
        idx = times.index(target_key)
    else:
        parsed = [datetime.fromisoformat(t).replace(tzinfo=dt_timezone.utc) for t in times]
        idx = min(range(len(parsed)), key=lambda i: abs((parsed[i] - target).total_seconds()))
        if abs((parsed[idx] - target).total_seconds()) > 3 * 3600:
            raise ValueError("Requested time is outside the available weather forecast window.")
    wind = float(hourly.get("wind_speed_10m", [0])[idx] or 0)
    rain = float(hourly.get("precipitation", [0])[idx] or 0)
    snow = float(hourly.get("snowfall", [0])[idx] or 0)
    return wind, rain, snow


def parse_departure(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed.astimezone(dt_timezone.utc)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok", "service": "Weather-Aware Truck Routing API"})


@api_view(["POST"])
def plan_route(request):
    try:
        origin = str(request.data.get("origin", "")).strip()
        destination = str(request.data.get("destination", "")).strip()
        departure_raw = request.data.get("departure_datetime")
        load_lb = float(request.data.get("load_weight_lb", 0))
        interval = int(request.data.get("checkpoint_miles", 25))
        forecast_offset = int(request.data.get("forecast_offset_hours", 0))

        if not origin or not destination or not departure_raw:
            return Response({"error": "Origin, destination and departure date/time are required."}, status=400)
        if load_lb < 0:
            return Response({"error": "Load weight cannot be negative."}, status=400)
        if interval not in [10, 25, 50]:
            return Response({"error": "Checkpoint interval must be 10, 25 or 50 miles."}, status=400)
        if not 0 <= forecast_offset <= 48:
            return Response({"error": "Forecast offset must be between 0 and 48 hours."}, status=400)

        departure = parse_departure(departure_raw) + timedelta(hours=forecast_offset)
        start = geocode(origin)
        end = geocode(destination)
        coords_text = f"{start[0]},{start[1]};{end[0]},{end[1]}"
        route_response = requests.get(
            f"{OSRM_URL}/{coords_text}",
            params={"alternatives": "3", "steps": "false", "overview": "full", "geometries": "geojson"},
            timeout=35
        )
        route_response.raise_for_status()
        route_data = route_response.json()
        if route_data.get("code") != "Ok" or not route_data.get("routes"):
            return Response({"error": "The routing service could not find a driving route for these locations."}, status=502)

        routes = []
        for index, route in enumerate(route_data["routes"]):
            coordinates = route["geometry"]["coordinates"]
            duration_seconds = float(route["duration"])
            distance_miles = float(route["distance"]) / 1609.344
            checkpoints_raw = route_checkpoints(coordinates, interval)
            checkpoints = []
            severe_miles = high_miles = 0.0
            total_score = 0.0
            for point, distance_at_point in checkpoints_raw:
                fraction = min(distance_at_point / distance_miles, 1.0) if distance_miles else 0
                eta = departure + timedelta(seconds=duration_seconds * fraction)
                wind, rain, snow = get_weather(point[1], point[0], eta)
                risk, breakdown = classify_weather(wind, rain, snow, load_lb)
                segment_miles = min(float(interval), max(0.0, distance_at_point - (checkpoints[-1]["distance_miles"] if checkpoints else 0.0)))
                if risk == "Severe":
                    severe_miles += segment_miles
                if risk == "High":
                    high_miles += segment_miles
                total_score += RISK_SCORE[risk]
                checkpoints.append({
                    "latitude": point[1], "longitude": point[0],
                    "distance_miles": round(distance_at_point, 1),
                    "segment_miles": round(segment_miles, 1),
                    "eta": eta.isoformat(),
                    "wind_mph": round(wind, 1),
                    "rain_in_hr": round(rain, 3),
                    "snow_in_hr": round(snow, 3),
                    "risk": risk,
                    "risk_breakdown": breakdown,
                })
            avg_risk = total_score / len(checkpoints) if checkpoints else 0
            no_travel = any(c["risk"] == "No Travel" for c in checkpoints)
            routes.append({
                "id": index + 1,
                "name": f"Route {index + 1}",
                "coordinates": coordinates,
                "distance_miles": round(distance_miles, 1),
                "duration_hours": round(duration_seconds / 3600, 2),
                "eta": (departure + timedelta(seconds=duration_seconds)).isoformat(),
                "severe_miles": round(severe_miles, 1),
                "high_miles": round(high_miles, 1),
                "average_risk_score": round(avg_risk, 2),
                "no_travel": no_travel,
                "checkpoints": checkpoints,
            })

        routes.sort(key=lambda r: (
            r["severe_miles"], r["high_miles"],
            r["average_risk_score"], r["duration_hours"]
        ))
        for rank, route in enumerate(routes, start=1):
            route["rank"] = rank
            route["recommended"] = rank == 1 and not route["no_travel"]
        recommended = next((r["id"] for r in routes if r["recommended"]), None)
        return Response({
            "origin": origin,
            "destination": destination,
            "routes": routes,
            "recommended_route_id": recommended,
            "route_count": len(routes),
            "message": (
                f"{len(routes)} route option(s) returned by the routing provider."
                if len(routes) < 3 else "Three route options generated."
            ),
            "forecast_offset_hours": forecast_offset,
            "checkpoint_interval_miles": interval,
        })
    except requests.RequestException as exc:
        return Response({"error": f"An external API request failed: {str(exc)}"}, status=502)
    except (ValueError, TypeError, KeyError, IndexError) as exc:
        return Response({"error": str(exc)}, status=400)
