"""AQI categories and threshold-based weather alerts."""
import math


US_AQI_BANDS = (
    (50, "Good", "#15803d"),
    (100, "Moderate", "#a16207"),
    (150, "Unhealthy for Sensitive Groups", "#c2410c"),
    (200, "Unhealthy", "#b42318"),
    (300, "Very Unhealthy", "#7e22ce"),
    (float("inf"), "Hazardous", "#7f1d1d"),
)


def air_quality_assessment(air_quality: dict | None) -> dict:
    """Map the live Open-Meteo U.S. AQI to its EPA category and guidance."""
    air_quality = air_quality or {}
    value = air_quality.get("us_aqi")
    if value is None:
        return {
            "value": None, "category": "Unavailable", "category_color": "#64748b",
            "card_color": "#64748b", "background": "#f1f5f9",
            "sensitive_precaution": "Air quality data is not available for this report.",
            "general_precaution": "No AQI-based guidance is available.",
        }

    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        numeric_value = float("nan")
    if not math.isfinite(numeric_value) or numeric_value < 0:
        return {
            "value": None, "category": "Unavailable", "category_color": "#64748b",
            "card_color": "#64748b", "background": "#f1f5f9",
            "sensitive_precaution": "Air quality data could not be interpreted.",
            "general_precaution": "No AQI-based guidance is available.",
        }
    _, category, category_color = next(band for band in US_AQI_BANDS if numeric_value <= band[0])
    if numeric_value <= 50:
        sensitive = "Air quality is satisfactory; no special AQI precautions are indicated."
        general = "Air quality is satisfactory for the general public."
        background, card_color = "#f0fdf4", "#15803d"
    elif numeric_value <= 100:
        sensitive = "Unusually sensitive people should monitor symptoms and consider reducing prolonged exertion if affected."
        general = "Most people are unlikely to be affected at this level."
        background, card_color = "#fffbeb", "#a16207"
    elif numeric_value <= 150:
        sensitive = "People with heart or lung disease, children, and older adults should reduce prolonged or heavy exertion."
        general = "The general public is less likely to be affected, but sensitive individuals may experience symptoms."
        background, card_color = "#fff7ed", "#c2410c"
    elif numeric_value <= 200:
        sensitive = "Sensitive groups should avoid prolonged or heavy exertion and follow their clinician's existing care plan."
        general = "Some of the general public may experience effects; consider reducing prolonged or heavy exertion."
        background, card_color = "#fef2f2", "#b42318"
    elif numeric_value <= 300:
        sensitive = "People with heart or lung disease, children, and older adults should avoid outdoor exertion. People with asthma should follow their asthma action plan."
        general = "Health effects are increased for everyone; avoid long or intense outdoor exertion and limit exposure."
        background, card_color = "#fff1f2", "#b42318"
    else:
        sensitive = "Sensitive groups should avoid outdoor exposure and follow local public-health guidance."
        general = "Emergency-level air quality: everyone should avoid outdoor exposure and follow local public-health guidance."
        background, card_color = "#fff1f2", "#991b1b"

    return {
        "value": numeric_value, "category": category, "category_color": category_color,
        "card_color": card_color, "background": background,
        "sensitive_precaution": sensitive, "general_precaution": general,
    }


def weather_alerts(weather: dict) -> list[dict]:
    alerts = []
    rain = weather.get("rain_probability")
    rain_today = weather.get("rainfall_today")
    temperature = weather.get("temperature")
    wind = weather.get("wind_max_today")
    uv = weather.get("uv_max")
    visibility = weather.get("visibility")

    if (rain is not None and rain >= 70) or (rain_today is not None and rain_today >= 20):
        alerts.append({
            "title": "Heavy rainfall potential", "severity": "warning",
            "detail": f"Next-12-hour rain probability: {_show(rain, '%')}; forecast total today: {_show(rain_today, ' mm')}.",
        })
    if temperature is not None and temperature >= 35:
        alerts.append({"title": "High temperature", "severity": "warning", "detail": f"Current temperature: {temperature}°C (35°C alert threshold)."})
    if wind is not None and wind >= 45:
        alerts.append({"title": "Strong winds", "severity": "warning", "detail": f"Forecast maximum wind today: {wind} km/h (45 km/h alert threshold)."})
    if uv is not None and uv >= 6:
        alerts.append({"title": "High UV exposure", "severity": "warning", "detail": f"Today's maximum UV index: {uv} (6 alert threshold)."})
    if visibility is not None and visibility < 1:
        alerts.append({"title": "Reduced visibility", "severity": "warning", "detail": f"Current visibility: {visibility} km (below 1 km threshold)."})
    if not alerts:
        alerts.append({"title": "No threshold alerts", "severity": "info", "detail": "No alert thresholds were reached from the weather values available for this report."})
    return alerts


def _show(value, unit=""):
    return "unavailable" if value is None else f"{value}{unit}"
