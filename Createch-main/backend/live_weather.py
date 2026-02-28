from __future__ import annotations

from typing import Dict, Tuple

import requests


def infer_region(temp_c: float, humidity_pct: float, rain_mm: float) -> str:
    if temp_c <= 16:
        return "cold"
    if humidity_pct >= 80 and rain_mm >= 2:
        return "coastal"
    if humidity_pct >= 75:
        return "hot_humid"
    if temp_c >= 35 and humidity_pct <= 45:
        return "hot_dry"
    if 20 <= temp_c <= 30 and 45 <= humidity_pct <= 75:
        return "temperate"
    return "composite"


def geocode_place(place: str) -> Tuple[float, float, str]:
    resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": place, "count": 1, "language": "en", "format": "json"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results") or []
    if not results:
        raise ValueError(f"No location match found for '{place}'")
    top = results[0]
    return float(top["latitude"]), float(top["longitude"]), str(top.get("name", place))


def fetch_live_conditions(place: str) -> Dict[str, float | str]:
    lat, lon, resolved_name = geocode_place(place)
    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,precipitation",
            "timezone": "auto",
        },
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json().get("current", {})

    temp = float(data.get("temperature_2m", 30.0))
    humidity = float(data.get("relative_humidity_2m", 60.0))
    rain = float(data.get("precipitation", 0.0))
    region = infer_region(temp, humidity, rain)

    return {
        "place": resolved_name,
        "latitude": lat,
        "longitude": lon,
        "ambient_temp_c": temp,
        "relative_humidity_pct": humidity,
        "rainfall_mm_day": rain,
        "region_suggested": region,
    }
