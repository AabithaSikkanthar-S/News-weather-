"""Groq weather analysis: actual API output only, with explicit failures."""
import json
import logging

import requests

from config import settings
from recommendation_engine import air_quality_assessment

logger = logging.getLogger(__name__)


STRING_FIELDS = (
    "summary", "today_summary", "temperature_analysis", "humidity_analysis",
    "wind_analysis", "rainfall_analysis", "air_quality_analysis",
    "important_changes", "tomorrow_forecast",
)
LIST_FIELDS = ("recommendations", "precautions")


def analyze_weather(weather: dict) -> dict:
    """Return insight fields from the configured Groq model or an explicit error."""
    if not settings.groq_api_key:
        return {"error": "Groq analysis unavailable: GROQ_API_KEY is not configured."}
    if not settings.groq_model.strip():
        return {"error": "Groq analysis unavailable: GROQ_MODEL is empty."}

    prompt = {
        "location": {key: weather.get(key) for key in ("city", "region", "country", "report_time")},
        "current_conditions": {key: weather.get(key) for key in (
            "temperature", "feels_like", "condition", "humidity", "wind", "wind_direction_label",
            "gusts", "precipitation", "rain_probability", "cloud_cover", "pressure", "visibility",
        )},
        "today": {key: weather.get(key) for key in (
            "today_high", "today_low", "rainfall_today", "wind_max_today", "uv_max", "sunrise", "sunset",
        )},
        "hourly_forecast": weather.get("hourly") or [],
        "tomorrow_forecast": weather.get("tomorrow") or {},
        "air_quality": weather.get("air_quality") or {},
        "air_quality_assessment": air_quality_assessment(weather.get("air_quality")),
    }
    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.groq_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.groq_model.strip(),
                "messages": [
                    {"role": "system", "content": (
                        "You are a weather analyst. Base every statement on the supplied live weather and AQI data. "
                        "Do not invent values, categories, warnings, or forecast details. Analyze current conditions, "
                        "temperature, humidity, wind, rain probability, air quality, today's outlook, and tomorrow's "
                        "forecast. Use the supplied AQI category and include practical, data-grounded recommendations "
                        "and precautions. Do not repeat the numeric AQI category inaccurately. Return one valid JSON "
                        "object with string fields summary, today_summary, temperature_analysis, humidity_analysis, "
                        "wind_analysis, rainfall_analysis, air_quality_analysis, important_changes, tomorrow_forecast, "
                        "and arrays of concise strings recommendations and precautions. If a value is unavailable, "
                        "say it is unavailable."
                    )},
                    {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                ],
                "temperature": 0.2,
                "max_completion_tokens": 1600,
                "response_format": {"type": "json_object"},
            },
            timeout=40,
        )
        response.raise_for_status()
        result = json.loads(response.json()["choices"][0]["message"]["content"] or "{}")
        if not isinstance(result, dict):
            raise ValueError("Groq returned a JSON value instead of an object.")
        for field in STRING_FIELDS:
            if not isinstance(result.get(field), str) or not result[field].strip():
                raise ValueError(f"Groq response is missing the required '{field}' string field.")
        for field in LIST_FIELDS:
            values = result.get(field)
            if not isinstance(values, list) or not all(isinstance(item, str) and item.strip() for item in values):
                raise ValueError(f"Groq response is missing the required '{field}' string array.")
        result["title"] = f"Weather Intelligence — {weather.get('city') or 'Current Location'}"
        return result
    except requests.HTTPError as exc:
        error = _http_error_message(exc)
        logger.error("Groq chat completion failed: %s", error)
        return {"error": error}
    except requests.RequestException as exc:
        error = f"Groq request failed: {exc.__class__.__name__}: {exc}"
        logger.error("%s", error)
        return {"error": error}
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        error = f"Groq response could not be processed: {exc.__class__.__name__}: {exc}"
        logger.error("%s", error)
        return {"error": error}


def _http_error_message(exc: requests.HTTPError) -> str:
    response = exc.response
    status = response.status_code if response is not None else "unknown"
    code = message = ""
    if response is not None:
        try:
            error = response.json().get("error", {})
            code = str(error.get("code") or "")
            message = str(error.get("message") or "")
        except (ValueError, AttributeError):
            message = (response.text or "").strip()
    detail = ": ".join(part for part in (code, message) if part)[:400]
    request_id = response.headers.get("x-request-id") if response is not None else None
    request_detail = f" (request ID: {request_id})" if request_id else ""
    return f"Groq API returned HTTP {status}" + (f" — {detail}" if detail else "") + request_detail
