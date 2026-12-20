"""VEXAR AI NEWS BOT web dashboard server.

Runs on the Python standard library only. Start it from the project root:

    python -m vexar.webapp

Credits: VEXAR AI NEWS BOT by vegzam (aliabdolalinezhad@gmail.com,
https://github.com/vegzam).
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import json
import mimetypes
import re
import sqlite3
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from . import (
    config,
    credits,
    db,
    downloader,
    model_catalog,
    models,
    pipeline,
    scheduler,
    settings_store,
    state,
    sysinfo,
)

UI_DIR = (
    config.RESOURCE_DIR / "ui"
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent / "ui"
)

try:
    from telegram import Bot

    TELEGRAM_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    Bot = None
    TELEGRAM_AVAILABLE = False

STAT_KEYS = [
    "received",
    "reviewed",
    "duplicates",
    "selected",
    "page_ok",
    "page_failed",
    "text_extractable",
    "images",
    "translated",
    "rewritten",
    "published",
    "failed",
    "errors",
]


def _preset_label(preset: str, interval_minutes: int) -> str:
    labels = {
        "daily": "Once a day",
        "twice_daily": "Twice a day",
        "four_times_daily": "4 times a day",
        "hourly": "Every hour",
        "custom": "Custom interval",
    }
    if preset == "custom":
        if interval_minutes % 60 == 0:
            return f"Every {interval_minutes // 60} hours"
        return f"Every {interval_minutes} minutes"
    return labels.get(preset, f"Every {interval_minutes} minutes")


def build_overview() -> dict[str, Any]:
    settings = settings_store.load_settings()
    settings_store.apply_to_config(settings)
    schedule = settings["schedule"]
    try:
        article_count = db.count_sent_articles()
        db_ok = True
    except sqlite3.Error:
        article_count = 0
        db_ok = False
    stats = {key: int(state.runtime_stats.get(key, 0)) for key in STAT_KEYS}
    order = settings_store.category_ids(settings)
    language = model_catalog.normalize_language(settings.get("language"))
    model_settings = settings.get("models") or {}
    targets = model_catalog.target_specs(
        language,
        str(model_settings.get("llm_size") or "medium"),
        str(model_settings.get("translate_size") or "small"),
    )
    llm_spec = targets["llm"]
    tr_spec = targets.get("translate")
    hw = sysinfo.scan_system()
    return {
        "app_name": config.APP_NAME,
        "version": config.PROJECT_VERSION,
        "language": settings["language"],
        "news_language": language,
        "device": models.DEVICE,
        "models": {
            "mode": model_settings.get("mode", "local"),
            "llm_ready": downloader.target_ready("llm"),
            "translate_ready": downloader.target_ready("translate") if tr_spec else True,
            "llm_name": llm_spec.get("name", "LLM"),
            "translate_name": tr_spec.get("name") if tr_spec else "",
        },
        "articles": article_count,
        "db_ok": db_ok,
        "next_category": order[scheduler.read_rotation_index(order)] if order else "",
        "rotation_order": order,
        "categories": list(settings["categories"].keys()),
        "auto": {"enabled": False, "interval_minutes": schedule["interval_minutes"]},
        "schedule": {
            "preset": schedule["preset"],
            "interval_minutes": schedule["interval_minutes"],
            "label": _preset_label(schedule["preset"], schedule["interval_minutes"]),
        },
        "stats": stats,
        "last_processing_seconds": state.runtime_stats.get("last_processing_seconds", 0),
        "channel": config.CHANNEL_ID,
        "channel_id": settings["channel_id"],
        "channel_tags": settings["channel_tags"],
        "bot_ready": bool(TELEGRAM_AVAILABLE and config.BOT_TOKEN),
        "bot_token_set": bool(config.BOT_TOKEN),
        "telegram_library": TELEGRAM_AVAILABLE,
        "downloads": downloader.get_status(),
        "sources": {
            "default": len(config.RSS_FEEDS),
            "custom": len(settings["sources"]),
        },
        "system": {
            "db_path": str(config.DB_PATH),
            "settings_path": str(settings_store.SETTINGS_PATH),
            "pc_line": hw["one_line"],
            "rotation_file": str(config.ROTATION_FILE),
            "allow_repost": config.ALLOW_REPOST,
            "token_set": bool(config.BOT_TOKEN),
        },
        "credits": credits.credits_payload(),
    }


def list_articles(query: str = "", limit: int = 200) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit or 200), 500))
    sql = (
        "SELECT source, entry_id, title, url, fetched_at, published_at "
        "FROM articles ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ?"
    )
    try:
        with db.get_db_connection() as conn:
            rows = conn.execute(sql, (limit,)).fetchall()
    except sqlite3.Error:
        return []
    articles = [
        {
            "source": row[0],
            "entry_id": row[1],
            "title": row[2],
            "url": row[3],
            "fetched_at": row[4],
            "published_at": row[5],
        }
        for row in rows
    ]
    if query:
        needle = query.lower()
        articles = [
            item
            for item in articles
            if needle in (item["title"] or "").lower()
            or needle in (item["source"] or "").lower()
        ]
    return articles


def list_sources() -> dict[str, Any]:
    settings = settings_store.load_settings()
    custom = []
    for item in settings["sources"]:
        custom.append(
            {
                "name": item.get("name") or item.get("url"),
                "url": item["url"],
                "locked": False,
            }
        )
    defaults = [
        {"name": name, "url": url, "locked": True} for name, url in config.RSS_FEEDS.items()
    ]
    return {"defaults": defaults, "custom": custom}


def _normalize_url(url: str) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return url


def add_sources(items: list[dict[str, Any]]) -> dict[str, Any]:
    settings = settings_store.load_settings()
    existing = {item["url"] for item in settings["sources"]}
    existing.update(config.RSS_FEEDS.values())
    added, skipped = [], []
    for raw in items:
        url = _normalize_url(str(raw.get("url", "")))
        if not url:
            skipped.append({"url": raw.get("url"), "reason": "invalid URL"})
            continue
        if url in existing:
            skipped.append({"url": url, "reason": "already exists"})
            continue
        name = str(raw.get("name") or "").strip() or urlparse(url).netloc
        settings["sources"].append({"name": name, "url": url})
        existing.add(url)
        added.append({"name": name, "url": url})
    settings_store.save_settings(settings)
    return {"added": added, "skipped": skipped, "sources": list_sources()}


def delete_source(url: str) -> dict[str, Any]:
    settings = settings_store.load_settings()
    before = len(settings["sources"])
    settings["sources"] = [item for item in settings["sources"] if item["url"] != url]
    settings_store.save_settings(settings)
    return {"removed": before - len(settings["sources"]), "sources": list_sources()}


# ---------- Categories ----------

def list_categories() -> dict[str, Any]:
    settings = settings_store.load_settings()
    return {"categories": settings["categories"]}


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug[:32]


def add_category(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return 400, {"error": "Enter a category name."}
    cid = _slug(str(payload.get("id") or name))
    if not cid or not settings_store.CATEGORY_ID_RE.match(cid):
        return 400, {"error": "Use letters, numbers, or underscores for the category ID."}
    settings = settings_store.load_settings()
    if cid in settings["categories"]:
        return 400, {"error": f"Category '{cid}' already exists."}
    settings["categories"][cid] = {"name": name, "sources": []}
    settings_store.save_settings(settings)
    return 200, {"category_id": cid, "categories": settings["categories"]}


def delete_category(cid: str) -> tuple[int, dict[str, Any]]:
    settings = settings_store.load_settings()
    if cid not in settings["categories"]:
        return 404, {"error": "Category not found."}
    del settings["categories"][cid]
    settings_store.save_settings(settings)
    return 200, {"removed": cid, "categories": settings["categories"]}


def add_category_sources(category: str, items: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
    settings = settings_store.load_settings()
    if category not in settings["categories"]:
        return 404, {"error": "Category not found."}
    bucket = settings["categories"][category]["sources"]
    existing = {item["url"] for item in bucket}
    added, skipped = [], []
    for raw in items:
        url = _normalize_url(str(raw.get("url", "")))
        if not url:
            skipped.append({"url": raw.get("url"), "reason": "invalid URL"})
            continue
        if url in existing:
            skipped.append({"url": url, "reason": "already exists"})
            continue
        name = str(raw.get("name") or "").strip() or urlparse(url).netloc
        bucket.append({"name": name, "url": url})
        existing.add(url)
        added.append({"name": name, "url": url})
    settings_store.save_settings(settings)
    return 200, {"added": added, "skipped": skipped, "categories": settings["categories"]}


def delete_category_source(category: str, url: str) -> tuple[int, dict[str, Any]]:
    settings = settings_store.load_settings()
    if category not in settings["categories"]:
        return 404, {"error": "Category not found."}
    bucket = settings["categories"][category]["sources"]
    before = len(bucket)
    settings["categories"][category]["sources"] = [
        item for item in bucket if item["url"] != url
    ]
    settings_store.save_settings(settings)
    return 200, {
        "removed": before - len(settings["categories"][category]["sources"]),
        "categories": settings["categories"],
    }


def restore_default_categories() -> dict[str, Any]:
    settings = settings_store.load_settings()
    settings["categories"] = copy.deepcopy(settings_store.DEFAULT_CATEGORIES)
    settings_store.save_settings(settings)
    return {"categories": settings["categories"]}


# ---------- Settings ----------

def update_settings(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    settings = settings_store.load_settings()
    old_language = settings.get("language", "")
    old_models = dict(settings.get("models") or {})

    if "language" in payload:
        language = str(payload.get("language") or "").strip().lower()
        if language and language not in settings_store.LANGUAGES:
            return 400, {"error": "Unknown language."}
        settings["language"] = language

    if "channel_id" in payload:
        settings["channel_id"] = str(payload.get("channel_id") or "").strip()

    if "channel_tags" in payload:
        settings["channel_tags"] = settings_store._clean_tags(payload.get("channel_tags"))

    # The newest token replaces the old token. Only one token is stored.
    if str(payload.get("bot_token") or "").strip():
        settings["bot_token"] = str(payload["bot_token"]).strip()

    if "models" in payload and isinstance(payload["models"], dict):
        incoming = payload["models"]
        current = settings.get("models") or {"mode": "local", "llm_size": "medium", "translate_size": "small"}
        mode = str(incoming.get("mode", current["mode"])).strip().lower()
        if mode not in settings_store.MODEL_MODES:
            return 400, {"error": "Model mode must be local or online."}
        llm_size = str(incoming.get("llm_size", current["llm_size"])).strip().lower()
        if llm_size not in settings_store.MODEL_SIZES:
            return 400, {"error": "Model size must be small, medium or large."}
        translate_size = str(incoming.get("translate_size", current["translate_size"])).strip().lower()
        if translate_size not in settings_store.MODEL_SIZES:
            return 400, {"error": "Translator size must be small, medium or large."}
        settings["models"] = {
            "mode": mode,
            "llm_size": llm_size,
            "translate_size": translate_size,
        }

    if "online" in payload and isinstance(payload["online"], dict):
        incoming = payload["online"]
        current = settings.get("online") or {}
        provider = str(incoming.get("provider", current.get("provider", "openrouter"))).strip().lower()
        if provider not in model_catalog.ONLINE_PROVIDERS:
            return 400, {"error": "Unknown online provider."}
        # An empty API key keeps the saved key, like the bot token field.
        api_key = str(incoming.get("api_key") or "").strip() or str(current.get("api_key") or "")
        model = str(incoming.get("model", current.get("model", "")) or "").strip()
        # A custom base URL is only used by the custom provider.
        base_url = str(incoming.get("base_url") or "").strip() if provider == "custom" else ""
        settings["online"] = {
            "provider": provider,
            "api_key": api_key,
            "model": model,
            "base_url": base_url,
        }

    if "auto_download" in payload:
        settings["auto_download"] = bool(payload["auto_download"])

    saved = settings_store.save_settings(settings)
    new_models = saved.get("models") or {}
    if (
        saved.get("language", "") != old_language
        or new_models.get("llm_size") != old_models.get("llm_size")
        or new_models.get("translate_size") != old_models.get("translate_size")
    ):
        # The model targets changed. Stop old downloads so old files are not mixed with new ones.
        downloader.cancel_all()
    settings_store.apply_to_config(saved)
    return 200, {"settings": _public_settings(saved), "overview": build_overview()}


def _public_settings(settings: dict[str, Any]) -> dict[str, Any]:
    public = copy.deepcopy(settings)
    public["bot_token"] = ""
    public["bot_token_set"] = bool(settings.get("bot_token"))
    online = public.get("online") or {}
    saved_online = settings.get("online") or {}
    public["online"] = {
        "provider": online.get("provider", "openrouter"),
        "model": online.get("model", ""),
        "base_url": online.get("base_url", ""),
        "key_set": bool(saved_online.get("api_key")),
    }
    return public


def update_schedule(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    preset = str(payload.get("preset", "custom"))
    try:
        interval = int(payload.get("interval_minutes", 0))
    except (TypeError, ValueError):
        interval = 0
    if preset in settings_store.SCHEDULE_PRESETS:
        interval = settings_store.SCHEDULE_PRESETS[preset]
    elif preset != "custom":
        return 400, {"error": "Unknown schedule preset."}
    if interval < 5 or interval > 10080:
        return 400, {"error": "Interval must be between 5 and 10080 minutes."}
    settings = settings_store.load_settings()
    settings["schedule"] = {"preset": preset, "interval_minutes": interval}
    saved = settings_store.save_settings(settings)
    settings_store.apply_to_config(saved)
    return 200, {
        "schedule": {
            "preset": preset,
            "interval_minutes": interval,
            "label": _preset_label(preset, interval),
        }
    }


# ---------- Models and hardware ----------

def models_payload() -> dict[str, Any]:
    settings = settings_store.load_settings()
    catalog = model_catalog.catalog_payload(settings)
    hw = sysinfo.scan_system()
    selected = settings.get("models") or {}
    language = model_catalog.normalize_language(settings.get("language"))
    report = sysinfo.evaluate_requirements(
        language,
        str(selected.get("llm_size") or "medium"),
        str(selected.get("translate_size") or "small"),
        hw,
    )
    # Best size recommendations for each part on this PC.
    llm_rec = report["recommended_llm"]
    tr_rec = report["recommended_translate"]
    suggested = {
        "llm_size": llm_rec,
        "translate_size": tr_rec or "small",
    }
    return {
        "catalog": catalog,
        "settings": {
            "mode": selected.get("mode", "local"),
            "llm_size": selected.get("llm_size", "medium"),
            "translate_size": selected.get("translate_size", "small"),
            "auto_download": bool(settings.get("auto_download")),
        },
        "online": _public_settings(settings)["online"],
        "providers": model_catalog.online_providers_payload(),
        "hardware": hw,
        "report": report,
        "suggested": suggested,
        "downloads": downloader.get_status(),
    }


def run_pipeline_now(category: str) -> tuple[int, dict[str, Any]]:
    settings = settings_store.load_settings()
    settings_store.apply_to_config(settings)
    if category not in config.CATEGORIES and category not in settings["categories"]:
        return 400, {"ok": False, "error": f"Unknown category: {category}"}
    if not TELEGRAM_AVAILABLE:
        return 503, {
            "ok": False,
            "error": "The Telegram library is not installed. Install requirements.txt first.",
        }
    if not config.BOT_TOKEN:
        return 400, {"ok": False, "error": "The bot token is not set. Add it on the System page."}

    bot = Bot(token=config.BOT_TOKEN)
    context = SimpleNamespace(bot=bot)
    try:
        result = asyncio.run(pipeline.process_latest_article(context, category))
    except Exception as exc:  # pragma: no cover - network or Telegram errors
        return 500, {"ok": False, "error": str(exc)}
    return 200, {"ok": bool(result.get("success")), "result": result}


class Handler(BaseHTTPRequestHandler):
    server_version = "VexarAINewsBot/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # keep console quiet
        return

    # Helpers
    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 1_000_000:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, path: Path) -> None:
        try:
            resolved = path.resolve()
            resolved.relative_to(UI_DIR.resolve())
        except ValueError:
            self._send_json(404, {"error": "Not found"})
            return
        if not resolved.is_file():
            self._send_json(404, {"error": "Not found"})
            return
        data = resolved.read_bytes()
        ctype = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        if resolved.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif resolved.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif resolved.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # Routes
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        if route in ("/", "/index.html"):
            self._serve_file(UI_DIR / "index.html")
            return
        if route.startswith("/static/"):
            self._serve_file(UI_DIR / route.removeprefix("/static/"))
            return
        if route == "/api/overview":
            self._send_json(200, build_overview())
            return
        if route == "/api/articles":
            q = (query.get("q") or [""])[0]
            limit = (query.get("limit") or ["200"])[0]
            self._send_json(200, {"articles": list_articles(q, limit)})
            return
        if route == "/api/sources":
            self._send_json(200, list_sources())
            return
        if route == "/api/schedule":
            overview = build_overview()
            self._send_json(200, {"schedule": overview["schedule"]})
            return
        if route == "/api/categories":
            self._send_json(200, list_categories())
            return
        if route == "/api/downloads":
            self._send_json(200, downloader.get_status())
            return
        if route == "/api/models":
            self._send_json(200, models_payload())
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        route = urlparse(self.path).path
        payload = self._read_json()
        if route == "/api/sources":
            items = payload.get("items")
            if not isinstance(items, list):
                items = [{"name": payload.get("name", ""), "url": payload.get("url", "")}]
            self._send_json(200, add_sources([i for i in items if isinstance(i, dict)]))
            return
        if route == "/api/run":
            status, body = run_pipeline_now(str(payload.get("category", "")))
            self._send_json(status, body)
            return
        if route == "/api/categories":
            status, body = add_category(payload)
            self._send_json(status, body)
            return
        if route == "/api/categories/sources":
            category = str(payload.get("category", ""))
            items = payload.get("items")
            if not isinstance(items, list):
                items = [{"name": payload.get("name", ""), "url": payload.get("url", "")}]
            status, body = add_category_sources(
                category, [i for i in items if isinstance(i, dict)]
            )
            self._send_json(status, body)
            return
        if route == "/api/categories/restore":
            self._send_json(200, restore_default_categories())
            return
        if route == "/api/downloads":
            status, body = downloader.start_download(str(payload.get("target", "")))
            self._send_json(status, body)
            return
        if route == "/api/downloads/pause":
            status, body = downloader.pause_download(str(payload.get("target", "")))
            self._send_json(status, body)
            return
        if route == "/api/downloads/resume":
            status, body = downloader.resume_download(str(payload.get("target", "")))
            self._send_json(status, body)
            return
        if route == "/api/online/test":
            try:
                self._send_json(200, {"ok": True, "reply": models.online_test()})
            except Exception as exc:
                self._send_json(200, {"ok": False, "error": str(exc)})
            return
        if route == "/api/online/models":
            try:
                online = settings_store.load_settings().get("online") or {}
                provider = model_catalog.online_provider(str(online.get("provider") or ""))
                base_url = str(online.get("base_url") or "").strip() or provider.get("base_url", "")
                ids = models.fetch_online_models(
                    api_url=base_url,
                    api_key=str(online.get("api_key") or ""),
                    free_only=bool(provider.get("free_only")),
                )
                self._send_json(200, {"ok": True, "models": ids[:300]})
            except Exception as exc:
                self._send_json(200, {"ok": False, "error": str(exc)})
            return
        self._send_json(404, {"error": "Not found"})

    def do_PUT(self) -> None:  # noqa: N802
        route = urlparse(self.path).path
        payload = self._read_json()
        if route == "/api/schedule":
            status, body = update_schedule(payload)
            self._send_json(status, body)
            return
        if route == "/api/settings":
            status, body = update_settings(payload)
            self._send_json(status, body)
            return
        self._send_json(404, {"error": "Not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/sources":
            url = (query.get("url") or [""])[0]
            self._send_json(200, delete_source(unquote(url)))
            return
        if parsed.path == "/api/categories":
            cid = (query.get("id") or [""])[0]
            status, body = delete_category(cid)
            self._send_json(status, body)
            return
        if parsed.path == "/api/categories/sources":
            category = (query.get("category") or [""])[0]
            url = unquote((query.get("url") or [""])[0])
            status, body = delete_category_source(category, url)
            self._send_json(status, body)
            return
        if parsed.path == "/api/downloads":
            target = (query.get("target") or [""])[0]
            rel_path = unquote((query.get("path") or [""])[0])
            if target:
                status, body = downloader.delete_target(target)
            else:
                status, body = downloader.delete_downloaded(rel_path)
            self._send_json(status, body)
            return
        self._send_json(404, {"error": "Not found"})


def create_server(host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    settings_store.apply_to_config()
    # Create the articles table on a fresh install.
    try:
        db.init_db()
    except sqlite3.Error:
        pass
    try:
        downloader.auto_download_missing()
    except Exception:
        pass
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the VEXAR AI NEWS BOT dashboard.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = create_server(args.host, args.port)
    print(f"VEXAR AI NEWS BOT dashboard: http://{args.host}:{args.port}")
    print(f"Started: {datetime.now(timezone.utc).isoformat()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
