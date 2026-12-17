"""Environment-backed application settings."""
from dataclasses import dataclass
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    weather_city: str = os.getenv("WEATHER_CITY", "New Delhi")
    news_api_key: str = os.getenv("NEWS_API_KEY", "")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    gmail_address: str = os.getenv("GMAIL_ADDRESS", "")
    gmail_app_password: str = os.getenv("GMAIL_APP_PASSWORD", "")
    receiver_email: str = os.getenv("RECEIVER_EMAIL", "")
    smtp_host: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "465"))
    scheduler_db: str = os.getenv("SCHEDULER_DB", "weather_jobs.sqlite")


settings = Settings()
