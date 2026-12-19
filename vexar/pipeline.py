from __future__ import annotations

import asyncio
import random
import time
from typing import Any

from . import config, db, model_catalog, publisher, settings_store, sources, state, textproc
from .logging_setup import logger


# انتخاب خبر

def select_new_entry(entries):
    ordered = sorted(entries, key=lambda item: sources.entry_timestamp(item[1]), reverse=True)
    for source, entry in ordered:
        entry_id = sources.get_entry_id(entry)
        url = getattr(entry, "link", None)
        if not entry_id and not url:
            continue
        if db.already_sent(entry_id, url):
            state.runtime_stats["duplicates"] += 1
            logger.info("خبر تکراری رد شد: %s", url or entry_id)
            continue
        state.runtime_stats["selected"] += 1
        return source, entry, entry_id or url, False
    return None


def select_random_old_entry(entries):
    old = []
    for source, entry in entries:
        entry_id = sources.get_entry_id(entry)
        url = getattr(entry, "link", None)
        if (entry_id or url) and db.already_sent(entry_id, url):
            old.append((source, entry, entry_id or url, True))
    return random.choice(old) if old else None


def _sources_for_category(category: str, settings: dict[str, Any]) -> list[dict[str, str]]:
    specs = settings_store.category_sources(category, settings)
    if specs:
        return specs
    return [
        {"name": name, "url": config.RSS_FEEDS[name]}
        for name in config.CATEGORIES.get(category, [])
        if name in config.RSS_FEEDS
    ]


async def process_latest_article(
    context: Any,
    category: str,
    status_message=None,
):
    started = time.perf_counter()
    if state.pipeline_lock.locked():
        return {"success": False, "reason": "busy", "category": category}

    async with state.pipeline_lock:
        settings = settings_store.load_settings()
        settings_store.apply_to_config(settings)
        language = model_catalog.normalize_language(settings.get("language"))
        specs = _sources_for_category(category, settings)
        await publisher.update_status(
            status_message, f"📡 در حال بررسی منابع خبری...\nدسته: {category}"
        )
        entries = await asyncio.to_thread(sources.fetch_rss_specs, specs)
        state.runtime_stats["received"] += len(entries)
        state.runtime_stats["reviewed"] += len(entries)
        if not entries:
            state.runtime_stats["errors"] += 1
            state.runtime_stats["failed"] += 1
            return {"success": False, "reason": "rss_error", "category": category}

        selected = select_new_entry(entries)
        if selected is None:
            if config.ALLOW_REPOST:
                selected = select_random_old_entry(entries)
            if selected is None:
                logger.info("خبر جدیدی پیدا نشد؛ انتشار مجدد خودکار خاموش است")
                return {"success": False, "reason": "no_article", "category": category}

        source, entry, entry_id, repost = selected
        title = getattr(entry, "title", "خبر جدید")
        link = getattr(entry, "link", None)
        published_at = sources.entry_published_at(entry)

        if repost:
            await publisher.update_status(
                status_message, "🔁 خبر تازه‌ای پیدا نشد.\nدر حال انتخاب یک خبر قدیمی..."
            )
        else:
            await publisher.update_status(
                status_message, f"📰 خبر جدید پیدا شد.\nمنبع: {source}"
            )

        article_text = ""
        image_url = None
        if link:
            await publisher.update_status(
                status_message, f"🌐 در حال دریافت صفحه خبر...\nمنبع: {source}"
            )
            try:
                page = await asyncio.to_thread(sources.fetch_article_page, link)
                article_text = sources.extract_text_from_html(page)
                image_url = sources.extract_image_from_html(page, link)
                state.runtime_stats["page_ok"] += 1
                if article_text:
                    state.runtime_stats["text_extractable"] += 1
                if image_url:
                    state.runtime_stats["images"] += 1
            except Exception as exc:
                state.runtime_stats["page_failed"] += 1
                logger.warning("دریافت صفحه خبر ناموفق بود: %s", exc)

        if not image_url:
            image_url = sources.extract_image_from_entry(entry, link)
            if image_url:
                state.runtime_stats["images"] += 1

        # در مسیر عادی، متن واقعی صفحه در اولویت است؛ در خطای صفحه از RSS استفاده می‌شود.
        source_summary = article_text or getattr(entry, "summary", "")
        english_summary = sources.summarize_text(source_summary)
        if not english_summary:
            english_summary = title

        if language == "en":
            # English news need no translation at all.
            final_title, final_body = title, english_summary
        else:
            await publisher.update_status(status_message, "🔤 در حال ترجمه خبر...")
            final_title = textproc.translate_text(title, language)
            final_body = textproc.translate_text(english_summary, language)
            if textproc.has_language_text(final_title, language, 8) and textproc.has_language_text(
                final_body, language, 30
            ):
                state.runtime_stats["translated"] += 1

        await publisher.update_status(status_message, "✍️ در حال اصلاح و آماده‌سازی متن...")
        final_title, final_body, tags = textproc.improve_with_llm(
            title,
            article_text[:7000] or english_summary,
            final_title or title,
            final_body or english_summary,
            category,
            language,
        )
        if tags:
            final_body = final_body.rstrip() + "\n\n" + " ".join(tags)

        if not textproc.has_language_text(final_title, language, 8) or not textproc.has_language_text(
            final_body, language, 30
        ):
            state.runtime_stats["errors"] += 1
            state.runtime_stats["failed"] += 1
            logger.error("خروجی نهایی معتبر نیست؛ خبر قبل از انتشار متوقف شد")
            await publisher.update_status(
                status_message, "❌ خروجی نهایی معتبر نیست؛ انتشار متوقف شد."
            )
            return {
                "success": False,
                "reason": "invalid_language_output",
                "category": category,
                "source": source,
            }

        caption = publisher.build_caption(final_title or title, final_body, link, repost=repost)
        await publisher.update_status(
            status_message, "📤 متن آماده شد.\nدر حال انتشار در کانال..."
        )

        try:
            if image_url:
                try:
                    if len(caption) <= 1024:
                        await context.bot.send_photo(
                            chat_id=config.CHANNEL_ID,
                            photo=image_url,
                            caption=caption,
                            parse_mode="HTML",
                        )
                    else:
                        await context.bot.send_photo(
                            chat_id=config.CHANNEL_ID,
                            photo=image_url,
                        )
                        await context.bot.send_message(
                            chat_id=config.CHANNEL_ID, text=caption, parse_mode="HTML"
                        )
                except Exception as exc:
                    logger.warning("ارسال عکس ناموفق بود؛ متن ارسال می‌شود: %s", exc)
                    await context.bot.send_message(
                        chat_id=config.CHANNEL_ID, text=caption, parse_mode="HTML"
                    )
            else:
                await context.bot.send_message(
                    chat_id=config.CHANNEL_ID, text=caption, parse_mode="HTML"
                )
        except Exception:
            state.runtime_stats["errors"] += 1
            state.runtime_stats["failed"] += 1
            raise

        # بازنشر دوباره به عنوان خبر جدید در DB ثبت نمی‌شود.
        if not repost:
            await asyncio.to_thread(db.mark_sent, entry_id, source, title, link, published_at)

        state.runtime_stats["published"] += 1
        state.runtime_stats["last_processing_seconds"] = round(time.perf_counter() - started, 2)
        await publisher.update_status(status_message, "✅ خبر با موفقیت منتشر شد.")
        return {
            "success": True,
            "category": category,
            "source": source,
            "title": title,
            "image": bool(image_url),
            "repost": repost,
        }
