"""Fetch current regional headlines from RSS with NewsAPI search as fallback."""
from datetime import timezone
from email.utils import parsedate_to_datetime
from html import unescape
import re
import xml.etree.ElementTree as ET

import requests

from config import settings


NEWS_FEEDS = {
    "International": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
    "India": "https://news.google.com/rss/headlines/section/topic/NATION?hl=en-IN&gl=IN&ceid=IN:en",
}
NEWS_API_URL = "https://newsapi.org/v2"


class NewsServiceError(RuntimeError):
    """Raised when a news provider cannot be retrieved or parsed."""


def _fetch_news_api(params: dict) -> list[dict]:
    try:
        response = requests.get(
            f"{NEWS_API_URL}/everything", params=params, timeout=20,
            headers={"X-Api-Key": settings.news_api_key, "User-Agent": "AIWeatherAgent/1.0"},
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise NewsServiceError(f"NewsAPI request failed: {exc.__class__.__name__}") from exc
    if payload.get("status") != "ok":
        raise NewsServiceError(f"NewsAPI returned an error: {payload.get('message', 'unknown error')}")

    articles = []
    for article in payload.get("articles", []):
        title = (article.get("title") or "").strip()
        if not title or title == "[Removed]":
            continue
        source_value = article.get("source") or {}
        article_url = article.get("url") or ""
        articles.append({
            "title": title,
            "summary": _clean_text(article.get("description") or ""),
            "url": article_url,
            "source": source_value.get("name", "") if isinstance(source_value, dict) else str(source_value),
            "source_url": (source_value.get("url") or article_url) if isinstance(source_value, dict) else article_url,
            "published": (article.get("publishedAt") or "").replace("T", " ").replace("Z", " UTC"),
        })
    return articles


def _fetch_feed(url: str) -> list[dict]:
    try:
        response = requests.get(url, timeout=20, headers={"User-Agent": "AIWeatherAgent/1.0"})
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (requests.RequestException, ET.ParseError) as exc:
        raise NewsServiceError(f"News feed request failed: {exc.__class__.__name__}") from exc

    items = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = item.findtext("description") or ""
        summary = _clean_text(description)
        source_node = item.find("source")
        source = (source_node.text or "").strip() if source_node is not None else ""
        source_url = source_node.get("url", "") if source_node is not None else ""
        published = (item.findtext("pubDate") or "").strip()
        try:
            parsed_date = parsedate_to_datetime(published)
            if parsed_date.tzinfo is not None:
                published = parsed_date.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            else:
                published = parsed_date.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OverflowError):
            pass
        if title:
            items.append({"title": title, "summary": summary, "url": link,
                          "source": source, "source_url": source_url or link, "published": published})
    return items


def _merge_unique(primary: list[dict], backup: list[dict], limit: int = 2) -> list[dict]:
    merged, seen = [], set()
    for article in primary + backup:
        url = (article.get("url") or "").strip()
        parts = url.split("#", 1)[0].split("?", 1)[0].rstrip("/").casefold()
        title = re.sub(r"\W+", " ", _clean_text(article.get("title") or "").casefold()).strip()
        identities = {identity for identity in (parts, title) if identity}
        if identities and identities.isdisjoint(seen):
            merged.append(article)
            seen.update(identities)
        if len(merged) == limit:
            break
    return merged


def get_top_news() -> dict[str, list[dict]]:
    """Return exactly the first two current regional stories when available.

    Region-specific Google News feeds are primary because the configured
    NewsAPI account returns a successful but empty country=in response. If an
    RSS feed has fewer than two items, recent title searches fill the gap.
    """
    result = {}
    fallback_queries = {
        "International": {"q": '"world news"', "searchIn": "title"},
        "India": {"q": "India", "searchIn": "title"},
    }
    for region, feed_url in NEWS_FEEDS.items():
        try:
            primary = _fetch_feed(feed_url)
            rss_error = None
        except NewsServiceError as exc:
            primary, rss_error = [], exc

        headlines = _merge_unique(primary, [])
        api_error = None
        if len(headlines) < 2 and settings.news_api_key:
            try:
                backup = _fetch_news_api({
                    **fallback_queries[region], "language": "en",
                    "sortBy": "publishedAt", "pageSize": 100,
                })
                headlines = _merge_unique(headlines, backup)
            except NewsServiceError as exc:
                api_error = exc

        result[region] = headlines[:2]
        if len(result[region]) < 2:
            errors = [str(error) for error in (rss_error, api_error) if error]
            result[f"{region}_error"] = "; ".join(errors) or "Fewer than two current headlines were available."
    return result


def _clean_text(value: str) -> str:
    text = unescape(str(value or ""))
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\((?:https?://[^)]+)\)", r"\1", text)
    text = re.sub(r"(?:[*_~`#]){1,3}", "", text)
    return re.sub(r"\s+", " ", text).strip()
