from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from . import config, model_catalog

SETTINGS_PATH = config.BASE_DIR / "data" / "vexar_settings.json"

# Preset name -> interval in minutes.
SCHEDULE_PRESETS = {
    "daily": 1440,
    "twice_daily": 720,
    "four_times_daily": 360,
    "hourly": 60,
}

LANGUAGES = ("en", "fa", "ru")
MODEL_MODES = ("local", "online")
MODEL_SIZES = model_catalog.SIZES
CATEGORY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def _src(name: str, url: str) -> dict[str, str]:
    return {"name": name, "url": url}


DEFAULT_CATEGORIES: dict[str, dict[str, Any]] = {
    "social_media": {
        "name": "Social Media",
        "sources": [
            _src("TechCrunch Social", "https://techcrunch.com/category/social/feed/"),
            _src("The Verge", "https://www.theverge.com/rss/index.xml"),
            _src("Social Media Today", "https://www.socialmediatoday.com/feeds/news/"),
        ],
    },
    "tech": {
        "name": "Tech News",
        "sources": [
            _src("TechCrunch", "https://techcrunch.com/feed/"),
            _src("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
            _src("The Verge", "https://www.theverge.com/rss/index.xml"),
        ],
    },
    "gaming": {
        "name": "Gaming",
        "sources": [
            _src("IGN", config.RSS_FEEDS["IGN"]),
            _src("GameSpot", config.RSS_FEEDS["GameSpot"]),
            _src("PCGamer", config.RSS_FEEDS["PCGamer"]),
        ],
    },
    "playstation": {
        "name": "PlayStation",
        "sources": [
            _src("IGN", config.RSS_FEEDS["IGN"]),
            _src("GameSpot", config.RSS_FEEDS["GameSpot"]),
        ],
    },
    "pc": {
        "name": "PC",
        "sources": [
            _src("PCGamer", config.RSS_FEEDS["PCGamer"]),
            _src("GameSpot", config.RSS_FEEDS["GameSpot"]),
        ],
    },
    "hollywood": {
        "name": "Hollywood",
        "sources": [
            _src("Variety", config.RSS_FEEDS["Variety"]),
            _src("HollywoodReporter", config.RSS_FEEDS["HollywoodReporter"]),
        ],
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "language": "",
    "sources": [],
    "schedule": {"preset": "four_times_daily", "interval_minutes": 360},
    "bot_token": "",
    "channel_id": config.CHANNEL_ID,
    "channel_tags": [],
    "categories": copy.deepcopy(DEFAULT_CATEGORIES),
    "models": {"mode": "local", "llm_size": "medium", "translate_size": "small"},
    "online": {"provider": "openrouter", "api_key": "", "model": "", "base_url": ""},
    "auto_download": False,
}


def _clean_sources(raw: Any) -> list[dict[str, str]]:
    result = []
    if not isinstance(raw, list):
        return result
    for item in raw:
        if isinstance(item, dict) and str(item.get("url", "")).strip():
            url = str(item["url"]).strip()
            name = str(item.get("name") or "").strip() or url
            result.append({"name": name, "url": url})
    return result


def _clean_categories(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return copy.deepcopy(DEFAULT_CATEGORIES)
    result: dict[str, dict[str, Any]] = {}
    for cid, value in raw.items():
        cid = str(cid).strip().lower()
        if not CATEGORY_ID_RE.match(cid) or not isinstance(value, dict):
            continue
        name = str(value.get("name") or cid).strip() or cid
        result[cid] = {"name": name, "sources": _clean_sources(value.get("sources"))}
    return result


def _clean_tags(raw: Any) -> list[str]:
    if isinstance(raw, str):
        raw = re.split(r"[,\n]", raw)
    if not isinstance(raw, list):
        return []
    tags = []
    for item in raw:
        tag = str(item).strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = "#" + tag.replace(" ", "_")
        if tag not in tags:
            tags.append(tag[:60])
    return tags[:10]


def _merge_defaults(data: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    if not isinstance(data, dict):
        return merged

    language = str(data.get("language", "")).strip().lower()
    if language in LANGUAGES:
        merged["language"] = language

    merged["sources"] = _clean_sources(data.get("sources"))

    if isinstance(data.get("schedule"), dict):
        schedule = data["schedule"]
        preset = schedule.get("preset", merged["schedule"]["preset"])
        interval = schedule.get("interval_minutes", merged["schedule"]["interval_minutes"])
        try:
            interval = int(interval)
        except (TypeError, ValueError):
            interval = merged["schedule"]["interval_minutes"]
        merged["schedule"] = {"preset": str(preset), "interval_minutes": interval}

    # Only the newest token is kept. Saving a new token replaces the old one.
    merged["bot_token"] = str(data.get("bot_token", "") or "").strip()
    channel = str(data.get("channel_id", "") or "").strip()
    if channel:
        merged["channel_id"] = channel
    merged["channel_tags"] = _clean_tags(data.get("channel_tags"))

    if "categories" in data:
        merged["categories"] = _clean_categories(data.get("categories"))

    models = data.get("models")
    if isinstance(models, dict):
        mode = str(models.get("mode", "local")).strip().lower()
        if mode not in MODEL_MODES:
            mode = "local"
        llm_size = str(models.get("llm_size", "medium")).strip().lower()
        if llm_size not in MODEL_SIZES:
            llm_size = "medium"
        translate_size = str(models.get("translate_size", "small")).strip().lower()
        if translate_size not in MODEL_SIZES:
            translate_size = "small"
        merged["models"] = {
            "mode": mode,
            "llm_size": llm_size,
            "translate_size": translate_size,
        }

    online = data.get("online")
    if isinstance(online, dict):
        provider = str(online.get("provider", "openrouter")).strip().lower()
        if provider not in model_catalog.ONLINE_PROVIDERS:
            provider = model_catalog.DEFAULT_ONLINE_PROVIDER
        merged["online"] = {
            "provider": provider,
            "api_key": str(online.get("api_key", "") or "").strip(),
            "model": str(online.get("model", "") or "").strip(),
            "base_url": str(online.get("base_url", "") or "").strip(),
        }

    merged["auto_download"] = bool(data.get("auto_download", False))
    return merged


def load_settings() -> dict[str, Any]:
    if not SETTINGS_PATH.exists():
        return copy.deepcopy(DEFAULT_SETTINGS)
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(DEFAULT_SETTINGS)
    return _merge_defaults(data)


def save_settings(data: dict[str, Any]) -> dict[str, Any]:
    clean = _merge_defaults(data)
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return clean


def get_language(settings: dict[str, Any] | None = None) -> str:
    if settings is None:
        settings = load_settings()
    return model_catalog.normalize_language(settings.get("language"))


def category_ids(settings: dict[str, Any] | None = None) -> list[str]:
    if settings is None:
        settings = load_settings()
    ids = list((settings.get("categories") or {}).keys())
    return ids or list(config.CATEGORIES.keys())


def category_sources(
    category: str, settings: dict[str, Any] | None = None
) -> list[dict[str, str]]:
    """Return the saved RSS sources for a category as {name, url} items."""
    if settings is None:
        settings = load_settings()
    cats = settings.get("categories") or {}
    if category in cats:
        return [
            {"name": item.get("name") or item["url"], "url": item["url"]}
            for item in cats[category].get("sources", [])
            if str(item.get("url", "")).startswith(("http://", "https://"))
        ]
    # Fallback to the built-in category list (keeps old tests and configs working).
    names = config.CATEGORIES.get(category)
    if not names and category == "all":
        names = list(config.RSS_FEEDS)
    if not names:
        return []
    return [
        {"name": name, "url": config.RSS_FEEDS[name]}
        for name in names
        if name in config.RSS_FEEDS
    ]


def apply_to_config(settings: dict[str, Any] | None = None) -> None:
    """Apply saved settings to the running config."""
    if settings is None:
        settings = load_settings()
    config.BOT_TOKEN = str(settings.get("bot_token") or "").strip()
    channel = str(settings.get("channel_id") or "").strip()
    if channel:
        config.CHANNEL_ID = channel
    schedule = settings.get("schedule") or {}
    try:
        interval = int(schedule.get("interval_minutes") or config.AUTO_INTERVAL_MINUTES)
    except (TypeError, ValueError):
        interval = config.AUTO_INTERVAL_MINUTES
    config.AUTO_INTERVAL_MINUTES = max(5, interval)
    config.ACTIVE_LANGUAGE = model_catalog.normalize_language(settings.get("language"))
    models = settings.get("models") or {}
    config.MODELS_MODE = str(models.get("mode") or "local")
    paths = model_catalog.target_paths(
        config.ACTIVE_LANGUAGE,
        str(models.get("llm_size") or "medium"),
        str(models.get("translate_size") or "small"),
    )
    config.ACTIVE_LLM_PATH = config.BASE_DIR / paths["llm"]
    config.ACTIVE_TRANSLATE_PATH = (
        config.BASE_DIR / paths["translate"] if "translate" in paths else None
    )
    online = settings.get("online") or {}
    provider_id = str(online.get("provider") or model_catalog.DEFAULT_ONLINE_PROVIDER)
    provider = model_catalog.online_provider(provider_id)
    custom_url = str(online.get("base_url") or "").strip()
    model = str(online.get("model") or "").strip()
    key = str(online.get("api_key") or "").strip()
    if custom_url or model or key or provider_id != model_catalog.DEFAULT_ONLINE_PROVIDER:
        # The dashboard has online settings. Provider defaults fill empty fields.
        config.ONLINE_API_URL = custom_url or provider.get("base_url", "")
        config.ONLINE_MODEL = model or provider.get("default_model", "")
        config.ONLINE_API_KEY = key
    else:
        # Nothing saved in the dashboard: fall back to .env values.
        config.ONLINE_API_URL = config.ENV_ONLINE_API_URL
        config.ONLINE_MODEL = config.ENV_ONLINE_MODEL
        config.ONLINE_API_KEY = config.ENV_ONLINE_API_KEY
