# AI Weather and News Agent

Running `python main.py` automatically fetches the current forecast for the configured city, retrieves up to two current international and two India headlines, analyzes live weather data with Groq, and emails the complete report to `RECEIVER_EMAIL`. There are no prompts or menus. The terminal confirms delivery or prints the actual sending error. If Groq fails, the report identifies the AI analysis failure and the process exits with a nonzero status; no fabricated AI analysis is substituted.

## Configure and run locally

Python 3.10 or newer is required. Install dependencies and configure the city and optional Groq key:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `WEATHER_CITY`, `NEWS_API_KEY`, `GROQ_API_KEY`, `GROQ_MODEL`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and `RECEIVER_EMAIL` in `.env`, then run:

```powershell
python main.py
```

Open-Meteo provides weather and air quality without an API key. Regional Google News RSS feeds provide current international and Indian headlines; recent NewsAPI searches fill in if an RSS feed returns fewer than two. The US AQI category is determined from the live API reading. Gmail delivery uses `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=465`, and SSL; use a Google App Password for `GMAIL_APP_PASSWORD`. Set `GROQ_MODEL` to a model available to your Groq account; `openai/gpt-oss-20b` was verified with the configured account after the prior model returned `model_not_found`. Groq HTTP and response errors are included in the report and cause a nonzero process status. Weather or email failures also exit with a nonzero status.

## GitHub Actions

`.github/workflows/weather-report.yml` runs every day at 08:00 IST (02:30 UTC) and supports manual runs through **Actions → Automated Weather and News Report → Run workflow**. Configure repository variable `WEATHER_CITY` to select a location; it defaults to New Delhi. Add `NEWS_API_KEY`, `GROQ_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and `RECEIVER_EMAIL` as repository secrets. SMTP host and port default to Gmail SSL (`smtp.gmail.com:465`). Credentials are injected through the workflow environment and are not stored in source.

## Modules

- `main.py`: automatic report orchestration and console output.
- `weather_service.py`: Open-Meteo city geocoding, current conditions, hourly and daily forecast.
- `news_service.py`: the latest two international and India headlines from regional RSS feeds, with recent NewsAPI searches as fallback.
- `ai_analyzer.py`: live Groq weather analysis with HTTP diagnostics and explicit errors.
- `recommendation_engine.py`: threshold-based weather alerts and precautions.
- `config.py`: environment and `.env` settings.
- `email_service.py`, `scheduler.py`, `weather_template.html`: existing optional email and scheduling modules.

Temperatures are Celsius and wind speed is km/h.
