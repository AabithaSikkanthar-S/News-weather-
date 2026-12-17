"""Fetch city forecasts from Open-Meteo using a manually entered city."""
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo
import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Dense drizzle", 56: "Light freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Light freezing rain",
    67: "Heavy freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Light rain showers", 81: "Rain showers",
    82: "Violent rain showers", 85: "Light snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with light hail", 99: "Thunderstorm with heavy hail",
}


class WeatherServiceError(RuntimeError):
    pass


def _get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise WeatherServiceError(f"Weather service request failed: {exc}") from exc


def _optional_air_quality(latitude: float, longitude: float, timezone: str) -> dict[str, Any]:
    try:
        data = _get_json(AIR_QUALITY_URL, {
            "latitude": latitude, "longitude": longitude, "timezone": timezone,
            "current": "us_aqi,pm2_5,pm10",
        })
        current = data.get("current", {})
        return {key: current.get(key) for key in ("us_aqi", "pm2_5", "pm10")}
    except WeatherServiceError:
        return {"us_aqi": None, "pm2_5": None, "pm10": None}


def get_weather(city: str) -> dict[str, Any]:
    """Return normalized current, hourly, and next-day forecast for a typed city."""
    city = city.strip()
    if len(city) < 2:
        raise ValueError("Enter a city name with at least two characters.")
    locations = _get_json(GEOCODING_URL, {"name": city, "count": 1, "language": "en", "format": "json"}).get("results") or []
    if not locations:
        raise WeatherServiceError(f"No location found for '{city}'. Check the spelling and try again.")
    place = locations[0]
    params = {
        "latitude": place["latitude"], "longitude": place["longitude"],
        "timezone": "auto", "forecast_days": 2,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,cloud_cover,surface_pressure,visibility,uv_index",
        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,wind_speed_10m,visibility,uv_index",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,wind_speed_10m_max,wind_gusts_10m_max,uv_index_max,sunrise,sunset",
    }
    data = _get_json(FORECAST_URL, params)
    try:
        current = data["current"]
        hourly = data["hourly"]
        daily = data["daily"]
        now = datetime.fromisoformat(current["time"])
        hours = []
        for i, stamp in enumerate(hourly["time"]):
            hour = datetime.fromisoformat(stamp)
            if now.replace(tzinfo=None) <= hour.replace(tzinfo=None) and len(hours) < 12:
                visibility_m = _hourly_at(hourly, "visibility", i)
                hours.append({
                    "time": hour.strftime("%I %p").lstrip("0"),
                    "temperature": _round_or_none(_hourly_at(hourly, "temperature_2m", i)),
                    "feels_like": _round_or_none(_hourly_at(hourly, "apparent_temperature", i)),
                    "rain_chance": _hourly_at(hourly, "precipitation_probability", i),
                    "rainfall": _hourly_at(hourly, "precipitation", i),
                    "condition": WEATHER_CODES.get(_hourly_at(hourly, "weather_code", i), "Unknown"),
                    "wind": _round_or_none(_hourly_at(hourly, "wind_speed_10m", i)),
                    "visibility": _round_or_none(visibility_m / 1000) if visibility_m is not None else None,
                    "uv_index": _hourly_at(hourly, "uv_index", i),
                })
        timezone = data.get("timezone", "UTC")
        generated = datetime.now(ZoneInfo(timezone))
        air_quality = _optional_air_quality(place["latitude"], place["longitude"], timezone)
        future_hours = [h for h in hours if h["rain_chance"] is not None]
        today = 0
        tomorrow = 1
        return {
            "city": place["name"], "region": place.get("admin1", ""), "country": place.get("country", ""),
            "timezone": timezone, "report_time": current["time"],
            "generated_at": generated.strftime("%I:%M %p %Z").lstrip("0"),
            "date_label": f"{now.strftime('%A, %B')} {now.day}, {now.year}",
            "temperature": _round_or_none(current.get("temperature_2m")), "feels_like": _round_or_none(current.get("apparent_temperature")),
            "humidity": current.get("relative_humidity_2m"), "wind": _round_or_none(current.get("wind_speed_10m")),
            "wind_direction": current.get("wind_direction_10m"),
            "wind_direction_label": _wind_direction(current.get("wind_direction_10m")),
            "gusts": _round_or_none(current.get("wind_gusts_10m")), "precipitation": current.get("precipitation"),
            "rain_probability": max((h["rain_chance"] for h in future_hours), default=None),
            "cloud_cover": current.get("cloud_cover"), "pressure": current.get("surface_pressure"),
            "visibility": _round_or_none(current["visibility"] / 1000) if current.get("visibility") is not None else None,
            "uv_index": current.get("uv_index"), "uv_max": _daily_at(daily, "uv_index_max", today),
            "air_quality": air_quality,
            "condition": WEATHER_CODES.get(current.get("weather_code"), "Unknown"), "is_day": bool(current.get("is_day")),
            "today_high": _round_or_none(_daily_at(daily, "temperature_2m_max", today)),
            "today_low": _round_or_none(_daily_at(daily, "temperature_2m_min", today)),
            "rainfall_today": _daily_at(daily, "precipitation_sum", today),
            "wind_max_today": _round_or_none(_daily_at(daily, "wind_speed_10m_max", today)),
            "sunrise": _time_label(_daily_at(daily, "sunrise", today)),
            "sunset": _time_label(_daily_at(daily, "sunset", today)), "hourly": hours,
            "tomorrow": {"condition": WEATHER_CODES.get(_daily_at(daily, "weather_code", tomorrow), "Unknown"),
                         "high": _round_or_none(_daily_at(daily, "temperature_2m_max", tomorrow)),
                         "low": _round_or_none(_daily_at(daily, "temperature_2m_min", tomorrow)),
                         "rain_chance": _daily_at(daily, "precipitation_probability_max", tomorrow),
                         "wind": _round_or_none(_daily_at(daily, "wind_speed_10m_max", tomorrow)),
                         "rainfall": _daily_at(daily, "precipitation_sum", tomorrow)},
        }
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherServiceError("The forecast response was incomplete or could not be understood.") from exc


def _round_or_none(value):
    return round(value) if value is not None else None


def _daily_at(daily: dict, key: str, index: int):
    values = daily.get(key) or []
    return values[index] if len(values) > index else None


def _hourly_at(hourly: dict, key: str, index: int):
    values = hourly.get(key) or []
    return values[index] if len(values) > index else None


def _time_label(value):
    return value[-5:] if isinstance(value, str) and len(value) >= 5 else None


def _wind_direction(degrees):
    if degrees is None:
        return None
    points = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")
    return points[round(degrees / 22.5) % 16]
