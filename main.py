"""Fetch weather and news, then email the complete report automatically."""
import logging
import sys

from config import settings
from ai_analyzer import analyze_weather
from email_service import send_weather_email
from news_service import get_top_news
from weather_service import WeatherServiceError, get_weather


logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def main() -> int:
    city = settings.weather_city.strip()
    recipient = settings.receiver_email.strip()
    if not city:
        logger.error("WEATHER_CITY is empty; set it in the environment or .env file.")
        return 2
    if not recipient:
        logger.error("RECEIVER_EMAIL is empty; set it in the environment or .env file.")
        return 2
    try:
        weather = get_weather(city)
    except (ValueError, WeatherServiceError) as exc:
        logger.error("Could not fetch weather for %s: %s", city, exc)
        return 1

    # The news service records per-region errors, allowing a weather report to
    # be delivered even when a news provider is temporarily unavailable.
    news = get_top_news()
    insights = analyze_weather(weather)
    ai_failed = bool(insights.get("error"))
    if ai_failed:
        logger.error("%s", insights["error"])
    try:
        send_weather_email(recipient, "there", weather, news=news, insights=insights)
    except Exception as exc:
        logger.error("Email sending failed to %s: %s", recipient, exc)
        return 1

    print(f"Email sent successfully to {recipient}")
    return 1 if ai_failed else 0


if __name__ == "__main__":
    sys.exit(main())
