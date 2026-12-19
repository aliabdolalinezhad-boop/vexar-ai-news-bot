from __future__ import annotations

import calendar
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urljoin

try:
    import feedparser
except ImportError:
    feedparser = None

import requests
from bs4 import BeautifulSoup

from . import state
from .config import HEADERS, RSS_FEEDS
from .logging_setup import logger


# RSS و استخراج محتوا

def fetch_rss_specs(specs):
    """Fetch entries for source specs: list of {name, url} dicts."""
    if feedparser is None:
        raise RuntimeError("کتابخانه feedparser نصب نشده است؛ requirements.txt را نصب کنید.")
    result = []
    for spec in specs or []:
        name = str(spec.get("name") or spec.get("url") or "").strip()
        feed_url = str(spec.get("url") or "").strip()
        if not feed_url:
            continue
        try:
            feed = feedparser.parse(feed_url)
            entries = list(getattr(feed, "entries", []))
            state.runtime_stats["rss_entries"] += len(entries)
            logger.info("%s: %d خبر دریافت شد", name, len(entries))
            result.extend((name, entry) for entry in entries)
        except Exception as exc:
            state.runtime_stats["errors"] += 1
            logger.warning("دریافت RSS از %s ناموفق بود: %s", name, exc)
    return result


def fetch_rss_entries(sources: Optional[list[str]] = None):
    if feedparser is None:
        raise RuntimeError("کتابخانه feedparser نصب نشده است؛ requirements.txt را نصب کنید.")
    result = []
    targets = sources or list(RSS_FEEDS)
    specs = []
    for source in targets:
        if isinstance(source, dict):
            specs.append(source)
        elif source in RSS_FEEDS:
            specs.append({"name": source, "url": RSS_FEEDS[source]})
        elif str(source).startswith(("http://", "https://")):
            specs.append({"name": source, "url": str(source)})
    result = fetch_rss_specs(specs)
    return result


def entry_timestamp(entry) -> float:
    for key in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, key, None)
        if parsed:
            return float(calendar.timegm(parsed))
    published = getattr(entry, "published", None)
    if published:
        try:
            parsed = feedparser._parse_date(published)
            if parsed:
                return float(calendar.timegm(parsed))
        except Exception:
            pass
    return 0.0


def entry_published_at(entry) -> Optional[str]:
    timestamp = entry_timestamp(entry)
    if timestamp <= 0:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def get_entry_id(entry) -> Optional[str]:
    value = (
        getattr(entry, "id", None)
        or getattr(entry, "guid", None)
        or getattr(entry, "link", None)
    )
    return str(value) if value else None


def fetch_article_page(url: str, timeout: int = 15) -> str:
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response.text


def extract_image_from_html(html_text: str, base_url: str) -> Optional[str]:
    soup = BeautifulSoup(html_text, "html.parser")
    for attrs in ({"property": "og:image"}, {"name": "twitter:image"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            return urljoin(base_url, tag["content"])

    article = soup.select_one("article")
    images = article.find_all("img") if article else soup.find_all("img")
    for image in images:
        src = image.get("src") or image.get("data-src") or image.get("data-lazy-src")
        if not src or src.startswith("data:"):
            continue
        src = urljoin(base_url, src)
        if any(word in src.lower() for word in ("logo", "icon", "sprite")):
            continue
        return src
    return None


def extract_image_from_entry(entry, base_url: Optional[str] = None) -> Optional[str]:
    """Extract an image URL from common RSS media/enclosure fields."""
    candidates = []
    for field in ("media_content", "media_thumbnail", "enclosures", "links"):
        value = getattr(entry, field, None)
        if isinstance(value, list):
            candidates.extend(value)
    for item in candidates:
        if isinstance(item, dict):
            href = item.get("url") or item.get("href")
            mime = (item.get("type") or item.get("mime_type") or "").lower()
            if href and (mime.startswith("image/") or "image" in str(item).lower()):
                return urljoin(base_url or "", href) if base_url else href
    return None


def extract_text_from_html(html_text: str) -> str:
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "aside", "header", "footer", "nav", "form"]):
        tag.decompose()

    article = None
    for selector in (
        "article",
        "[itemprop='articleBody']",
        ".article-body",
        ".article-content",
        ".post-content",
        ".entry-content",
        "main",
        "#content",
    ):
        found = soup.select_one(selector)
        if found:
            article = found
            break
    article = article or soup.body or soup

    paragraphs = []
    for paragraph in article.find_all("p"):
        value = paragraph.get_text(" ", strip=True)
        if len(value) > 20:
            paragraphs.append(value)
    return "\n\n".join(paragraphs).strip()


def summarize_text(text: str, max_sentences: int = 3) -> str:
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    sentences = [item.strip() for item in sentences if len(item.strip()) > 30]
    if not sentences:
        return text[:700]
    summary = " ".join(sentences[:max_sentences])
    return summary[:900].rsplit(" ", 1)[0] + "..." if len(summary) > 900 else summary
