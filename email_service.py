"""Build the dynamic weather report and send it through Gmail SMTP."""
from datetime import datetime
from email.message import EmailMessage
from html import escape
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import smtplib
import ssl

from config import settings
from ai_analyzer import analyze_weather
from recommendation_engine import air_quality_assessment, weather_alerts

TEMPLATE = Path(__file__).with_name("weather_template.html")


def _safe(value) -> str:
    return escape(str(value if value is not None and value != "" else "Not available"))


def _with_unit(value, unit: str) -> str:
    return _safe("Not available" if value is None else f"{value}{unit}")


def _metric(label: str, value, unit: str = "") -> str:
    shown = "Not available" if value is None else f"{value}{unit}"
    return (f'<td class="metric-cell" width="50%" valign="top" style="width:50%;padding:5px;">'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;background:#F2F7F8;border:1px solid #DDE9EC;border-radius:10px;">'
            f'<tr><td style="padding:12px 14px;word-wrap:break-word;overflow-wrap:anywhere;">'
            f'<div style="font-size:11px;letter-spacing:.5px;color:#71818D;text-transform:uppercase;">{_safe(label)}</div>'
            f'<div style="font-size:15px;font-weight:bold;color:#263746;margin-top:5px;">{_safe(shown)}</div>'
            f'</td></tr></table></td>')


def _metric_grid(items: list[tuple[str, object, str]]) -> str:
    cells = [_metric(label, value, unit) for label, value, unit in items]
    rows = []
    for i in range(0, len(cells), 2):
        pair = cells[i:i + 2]
        if len(pair) == 1:
            pair.append('<td class="metric-cell" width="50%" style="width:50%;padding:5px;"></td>')
        rows.append("<tr>" + "".join(pair) + "</tr>")
    return "".join(rows)


def _hourly_rows(hours: list[dict]) -> str:
    labels = ("Time", "Condition", "Temperature", "Feels like", "Rain chance", "Rainfall", "Wind", "Visibility")
    fields = ("time", "condition", "temperature", "feels_like", "rain_chance", "rainfall", "wind", "visibility")
    units = ("", "", "°C", "°C", "%", " mm", " km/h", " km")
    rows = []
    for hour in hours[:12]:
        values = []
        for label, field, unit in zip(labels, fields, units):
            value = hour.get(field)
            shown = "Not available" if value is None else f"{value}{unit}"
            values.append(
                f'<td class="hour-cell" valign="top" style="padding:9px 6px;border-bottom:1px solid #DDE9EC;word-wrap:break-word;overflow-wrap:anywhere;">'
                f'<span class="hour-label" style="display:none;font-weight:bold;color:#71818D;">{label}: </span>{_safe(shown)}</td>'
            )
        rows.append('<tr class="hour-row">' + "".join(values) + "</tr>")
    if not rows:
        return '<tr><td colspan="8" style="padding:12px;color:#71818D;">Hourly forecast unavailable.</td></tr>'
    return "".join(rows)


def _analysis_rows(insights: dict) -> str:
    if insights.get("error"):
        return (
            '<tr><td style="padding:14px 16px;background:#fff1f2;border-left:5px solid #b42318;'
            'color:#7f1d1d;font-size:14px;line-height:1.6;word-wrap:break-word;overflow-wrap:anywhere;">'
            f'<strong>AI analysis unavailable</strong><br>{_safe(insights["error"])}</td></tr>'
        )
    sections = (
        ("Overall Weather Summary", "summary"), ("Temperature Analysis", "temperature_analysis"),
        ("Humidity Analysis", "humidity_analysis"),
        ("Rainfall Analysis", "rainfall_analysis"), ("Wind Condition Analysis", "wind_analysis"),
        ("Air Quality Analysis", "air_quality_analysis"),
        ("Important Weather Changes", "important_changes"),
        ("Today's Weather Summary", "today_summary"),
    )
    return "".join(
        '<tr><td style="padding:9px 0;border-bottom:1px solid #DDE9EC;word-wrap:break-word;overflow-wrap:anywhere;">'
        f'<div style="font-size:14px;font-weight:bold;color:#304D63;">{_safe(label)}</div>'
        f'<div style="font-size:14px;line-height:1.6;color:#263746;margin-top:4px;">{_safe(insights.get(key))}</div>'
        '</td></tr>' for label, key in sections
    )


def _analysis_list(insights: dict, field: str) -> str:
    if insights.get("error"):
        return (
            '<tr><td style="padding:5px 0;font-size:13px;line-height:1.5;color:#7f1d1d;">'
            f'Unavailable because Groq analysis failed: {_safe(insights["error"])}</td></tr>'
        )
    return "".join(
        '<tr><td style="padding:5px 0;font-size:14px;line-height:1.55;color:#263746;">'
        f'• {_safe(item)}</td></tr>' for item in insights.get(field, [])
    )


def _air_quality_card(assessment: dict, air_quality: dict) -> str:
    value = assessment.get("value")
    shown = "Unavailable" if value is None else f"{value:g}"
    category = _safe(assessment.get("category"))
    color = assessment.get("card_color", "#64748b")
    background = assessment.get("background", "#f1f5f9")
    category_color = assessment.get("category_color", color)
    return (
        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
        f'style="width:100%;margin:12px 0;background:{background};border:2px solid {color};border-left:8px solid {color};border-radius:12px;table-layout:fixed;">'
        '<tr><td style="padding:16px 18px;word-wrap:break-word;overflow-wrap:anywhere;">'
        '<div style="font-size:12px;font-weight:bold;letter-spacing:.8px;color:#475569;text-transform:uppercase;">AIR QUALITY ALERT · U.S. AQI</div>'
        f'<div style="font-size:32px;line-height:1.15;font-weight:bold;color:{color};margin-top:5px;">{_safe(shown)}</div>'
        f'<span style="display:inline-block;padding:5px 10px;margin-top:5px;border-radius:12px;background:{category_color};color:#FFFFFF;font-size:13px;font-weight:bold;">{category}</span>'
        f'<div style="font-size:14px;line-height:1.55;color:#263746;margin-top:11px;"><strong>Sensitive groups:</strong> {_safe(assessment.get("sensitive_precaution"))}</div>'
        f'<div style="font-size:14px;line-height:1.55;color:#263746;margin-top:6px;"><strong>General public:</strong> {_safe(assessment.get("general_precaution"))}</div>'
        f'<div style="font-size:12px;line-height:1.5;color:#64748b;margin-top:8px;">PM2.5: {_with_unit(air_quality.get("pm2_5"), " µg/m³")} · PM10: {_with_unit(air_quality.get("pm10"), " µg/m³")}</div>'
        '</td></tr></table>'
    )


def _alert_rows(alerts: list[dict]) -> str:
    rows = []
    for item in alerts:
        color, background = ("#b42318", "#fff1f2") if item.get("severity") == "danger" else ("#a16207", "#fffbeb") if item.get("severity") == "warning" else ("#527a8a", "#f1f5f9")
        rows.append(
            '<tr><td style="padding:5px 0;"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            f'style="width:100%;background:{background};border-left:5px solid {color};border-radius:8px;">'
            f'<tr><td style="padding:12px 14px;word-wrap:break-word;overflow-wrap:anywhere;"><strong style="color:{color};">{_safe(item["title"])}</strong>'
            f'<div style="font-size:13px;line-height:1.55;color:#263746;margin-top:4px;">{_safe(item["detail"])}</div></td></tr></table></td></tr>'
        )
    return "".join(rows)


def _news_rows(news: dict, region: str) -> str:
    headlines = news.get(region, [])
    if not headlines:
        message = news.get(region + "_error") or "No headlines were returned by the news providers."
        return f'<tr><td style="padding:12px 0;color:#71818D;">{_safe(message)}</td></tr>'
    rows = []
    for index, article in enumerate(headlines[:2], 1):
        title = _safe(article.get("title"))
        url = (article.get("url") or "").strip()
        parsed = urlparse(url)
        url_markup = ""
        if parsed.scheme in ("https", "http") and parsed.netloc:
            safe_url = escape(url, quote=True)
            title = f'<a href="{safe_url}" style="color:#304D63;text-decoration:underline;">{title}</a>'
            url_markup = f'<div style="font-size:12px;line-height:1.5;margin-top:5px;overflow-wrap:anywhere;"><a href="{safe_url}" style="color:#527A8A;">{safe_url}</a></div>'
        source = _safe(article.get("source") or "Not available")
        published = article.get("published") or "Not available"
        source_url = (article.get("source_url") or url).strip()
        source_parsed = urlparse(source_url)
        if source_parsed.scheme in ("https", "http") and source_parsed.netloc:
            source = f'<a href="{escape(source_url, quote=True)}" style="color:#527A8A;text-decoration:underline;">{source}</a>'
        rows.append(
            '<tr><td style="padding:12px 0;border-bottom:1px solid #DDE9EC;word-wrap:break-word;overflow-wrap:anywhere;">'
            f'<div style="font-size:15px;line-height:1.5;font-weight:bold;color:#304D63;">{index}. {title}</div>'
            f'<div style="font-size:14px;line-height:1.6;color:#263746;margin-top:5px;">{_safe(article.get("summary"))}</div>'
            f'<div style="font-size:12px;line-height:1.5;color:#71818D;margin-top:5px;">Source: {source} · Published: {_safe(published)}</div>'
            f'{url_markup}'
            '</td></tr>'
        )
    return "".join(rows)


def _plain_text_report(weather: dict, insights: dict, news: dict) -> str:
    aq = weather.get("air_quality") or {}
    aq_assessment = air_quality_assessment(aq)
    lines = [
        f"AI WEATHER & NEWS REPORT — {weather.get('city', 'Location')}",
        f"{weather.get('date_label', '')} · {weather.get('generated_at', '')}", "",
        "CURRENT WEATHER",
        f"Condition: {weather.get('condition', 'Not available')}",
        f"Temperature: {weather.get('temperature', 'Not available')}°C",
        f"Humidity: {weather.get('humidity', 'Not available')}%",
        f"Wind: {weather.get('wind', 'Not available')} km/h", "",
        "AIR QUALITY",
        f"U.S. AQI: {aq_assessment.get('value') if aq_assessment.get('value') is not None else 'Unavailable'} · {aq_assessment.get('category')}",
        f"Sensitive groups: {aq_assessment.get('sensitive_precaution')}",
        f"General public: {aq_assessment.get('general_precaution')}", "",
        "AI WEATHER INTELLIGENCE",
    ]
    if insights.get("error"):
        lines.append(f"AI analysis unavailable: {insights['error']}")
    else:
        for label, key in (("Overall Weather Summary", "summary"), ("Temperature Analysis", "temperature_analysis"),
                           ("Humidity Analysis", "humidity_analysis"), ("Rainfall Analysis", "rainfall_analysis"),
                           ("Wind Condition Analysis", "wind_analysis"), ("Air Quality Analysis", "air_quality_analysis"),
                           ("Important Weather Changes", "important_changes"), ("Today's Summary", "today_summary")):
            lines.append(f"{label}: {insights[key]}")
        lines.extend(["", "RECOMMENDATIONS", *[f"- {item}" for item in insights["recommendations"]]])
        lines.extend(["", "PRECAUTIONS", *[f"- {item}" for item in insights["precautions"]]])
    lines.extend(["", "WEATHER ALERTS AND PRECAUTIONS"])
    lines.extend(f"- {item['title']}: {item['detail']}" for item in weather_alerts(weather))
    tomorrow = weather.get("tomorrow", {})
    lines.extend(["", "TOMORROW'S FORECAST", insights.get("tomorrow_forecast", "AI forecast analysis unavailable.")])
    lines.extend([f"Condition: {tomorrow.get('condition', 'Not available')}",
                  f"High: {tomorrow.get('high', 'Not available')}°C",
                  f"Low: {tomorrow.get('low', 'Not available')}°C"])
    for region in ("International", "India"):
        lines.extend(["", f"{region.upper()} NEWS — TOP 2"])
        headlines = news.get(region, [])[:2]
        if not headlines:
            lines.append(news.get(region + "_error", "No headlines were returned by the news providers."))
        for index, article in enumerate(headlines, 1):
            lines.append(f"{index}. {article.get('title', 'Untitled')}")
            if article.get("summary"):
                lines.append(f"   {article['summary']}")
            lines.append(f"   Source: {article.get('source') or 'Not available'}")
            lines.append(f"   Published: {article.get('published') or 'Not available'}")
            if article.get("url"):
                lines.append(f"   URL: {article['url']}")
    return "\n".join(lines)


def _greeting(weather: dict) -> str:
    try:
        now = datetime.now(ZoneInfo(weather.get("timezone", "UTC")))
        return "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
    except Exception:
        return "Hello"


def _icon(condition: str) -> str:
    text = condition.lower()
    if "thunder" in text: return "⛈"
    if "rain" in text or "drizzle" in text: return "🌧"
    if "snow" in text: return "❄"
    if "fog" in text: return "🌫"
    if "clear" in text: return "☀"
    return "☁"


def build_report(
    weather: dict,
    name: str = "there",
    news: dict | None = None,
    insights: dict | None = None,
) -> tuple[str, dict, list[dict]]:
    news = news or {}
    insights = insights if insights is not None else analyze_weather(weather)
    alerts = weather_alerts(weather)
    location = ", ".join(filter(None, [weather.get("city"), weather.get("region"), weather.get("country")]))
    aq = weather.get("air_quality") or {}
    aq_assessment = air_quality_assessment(aq)
    metrics = [
        ("Temperature", weather.get("temperature"), "°C"), ("Feels like", weather.get("feels_like"), "°C"),
        ("Humidity", weather.get("humidity"), "%"), ("Rainfall now", weather.get("precipitation"), " mm"),
        ("Rain probability · next 12h max", weather.get("rain_probability"), "%"),
        ("Wind speed", weather.get("wind"), " km/h"),
        ("Wind direction", f"{weather.get('wind_direction_label')} ({weather.get('wind_direction')}°)" if weather.get("wind_direction") is not None else None, ""),
        ("Wind gusts", weather.get("gusts"), " km/h"), ("Cloud cover", weather.get("cloud_cover"), "%"),
        ("Surface pressure", weather.get("pressure"), " hPa"), ("Visibility", weather.get("visibility"), " km"),
        ("UV index · current", weather.get("uv_index"), ""), ("UV index · today's max", weather.get("uv_max"), ""),
        ("Air quality · US AQI", aq.get("us_aqi"), ""),
        ("PM2.5", aq.get("pm2_5"), " µg/m³"), ("Sunrise", weather.get("sunrise"), ""),
        ("Sunset", weather.get("sunset"), ""),
    ]
    tomorrow = weather.get("tomorrow", {})
    # The values are already escaped before substitution. Generated row fragments
    # use the same escape helper for every dynamic cell.
    values = {
        "primary": "#5B91A3", "navy": "#141E2B", "secondary": "#304D63", "light_blue": "#E5F0F3",
        "mint": "#D1EAE2", "white": "#FFFFFF", "main_text": "#263746", "muted": "#71818D",
        "greeting": _safe(_greeting(weather)), "name": _safe(name), "location": _safe(location),
        "date": _safe(weather.get("date_label")), "generated_at": _safe(weather.get("generated_at")),
        "title": _safe(insights.get("title") or f"Weather Intelligence — {weather.get('city', 'Current Location')}"),
        "condition": _safe(weather.get("condition")),
        "icon": _safe(_icon(weather.get("condition", ""))), "temperature": _with_unit(weather.get("temperature"), "°C"),
        "feels_like": _with_unit(weather.get("feels_like"), "°C"), "high": _with_unit(weather.get("today_high"), "°C"),
        "low": _with_unit(weather.get("today_low"), "°C"), "summary": _safe(insights.get("summary")),
        "metrics": _metric_grid(metrics), "hourly_rows": _hourly_rows(weather.get("hourly") or []),
        "analysis_rows": _analysis_rows(insights), "alerts": _alert_rows(alerts),
        "air_quality_card": _air_quality_card(aq_assessment, aq),
        "recommendations_rows": _analysis_list(insights, "recommendations"),
        "precautions_rows": _analysis_list(insights, "precautions"),
        "international_news_rows": _news_rows(news, "International"),
        "india_news_rows": _news_rows(news, "India"),
        "tomorrow_condition": _safe(tomorrow.get("condition")), "tomorrow_high": _with_unit(tomorrow.get("high"), "°C"),
        "tomorrow_low": _with_unit(tomorrow.get("low"), "°C"), "tomorrow_rain": _with_unit(tomorrow.get("rain_chance"), "%"),
        "tomorrow_wind": _with_unit(tomorrow.get("wind"), " km/h"),
        "tomorrow_summary": _safe(insights.get("tomorrow_forecast", "AI forecast analysis unavailable.")),
        "ai_note": "",
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template, insights, alerts


def send_weather_email(
    recipient: str,
    name: str,
    weather: dict,
    news: dict | None = None,
    insights: dict | None = None,
) -> tuple[dict, dict]:
    if not settings.gmail_address or not settings.gmail_app_password:
        raise RuntimeError("Set GMAIL_ADDRESS and GMAIL_APP_PASSWORD in your .env file before sending email.")
    if not recipient:
        raise RuntimeError("Set RECEIVER_EMAIL in your .env file before sending email.")
    html, insights, alerts = build_report(weather, name, news, insights)
    message = EmailMessage()
    message["Subject"] = f"Weather Intelligence · {weather.get('city', 'Current Location')}"
    message["From"] = settings.gmail_address
    message["To"] = recipient
    message.set_content(_plain_text_report(weather, insights, news or {}))
    message.add_alternative(html, subtype="html")
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=30) as smtp:
            smtp.login(settings.gmail_address, settings.gmail_app_password)
            smtp.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError(f"Gmail SMTP authentication failed: {exc}") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise RuntimeError(f"Could not connect to Gmail SMTP or send the message: {exc}") from exc
    return insights, alerts
