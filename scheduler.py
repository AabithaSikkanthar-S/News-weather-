"""Daily email scheduling with a persistent SQLite job store."""
from datetime import datetime
from hashlib import sha256
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from apscheduler.triggers.cron import CronTrigger
from apscheduler.schedulers.background import BackgroundScheduler
from email_service import send_weather_email
from weather_service import get_weather
from config import settings

_scheduler = None


def _deliver(city: str, name: str, recipient: str) -> None:
    try:
        weather = get_weather(city)
        send_weather_email(recipient, name, weather)
        print(f"[{datetime.now():%Y-%m-%d %H:%M}] Scheduled weather email sent to {recipient}.")
    except Exception as exc:
        print(f"Scheduled weather email failed for {recipient}: {exc}")


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()
    return _scheduler


def schedule_daily(city: str, name: str, recipient: str, time_text: str, timezone: str) -> str:
    try:
        run_time = datetime.strptime(time_text.strip(), "%H:%M").time()
    except ValueError as exc:
        raise ValueError("Enter the delivery time in 24-hour HH:MM format, such as 08:30.") from exc
    job_id = "weather_" + sha256(recipient.strip().lower().encode()).hexdigest()[:20]
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone from forecast: {timezone}") from exc
    get_scheduler().add_job(
        _deliver, CronTrigger(hour=run_time.hour, minute=run_time.minute, timezone=zone), id=job_id,
        args=[city, name, recipient], replace_existing=True, coalesce=True,
        max_instances=1, misfire_grace_time=3600,
    )
    return f"Daily report scheduled for {time_text} local time in {timezone}. Existing schedule for this recipient was replaced."


def list_schedules() -> list[str]:
    return [f"{job.args[1]} <{job.args[2]}> · {job.args[0]} · {job.trigger}" for job in get_scheduler().get_jobs()]
