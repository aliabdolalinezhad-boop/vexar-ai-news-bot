from __future__ import annotations

import asyncio
from typing import Any

try:
    from telegram import Update
    from telegram.ext import Application, ApplicationBuilder, CommandHandler, ContextTypes
except ImportError:
    Update = Any
    Application = Any
    ApplicationBuilder = None
    CommandHandler = None

    class ContextTypes:
        DEFAULT_TYPE = Any

from . import config, db, models, pipeline, scheduler, settings_store, state
from .logging_setup import logger


def _known_categories() -> list[str]:
    ids = settings_store.category_ids()
    for name in config.CATEGORIES:
        if name not in ids:
            ids.append(name)
    return ids


# دستورات ربات
async def news_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != "private":
        await update.message.reply_text("لطفاً این دستور را در گفت‌وگوی خصوصی با ربات اجرا کن.")
        return

    order = scheduler.rotation_order()
    category = context.args[0].lower() if context.args else order[scheduler.read_rotation_index(order)]
    if category not in _known_categories():
        await update.message.reply_text(
            f"این دسته را ندارم: {category}\nدسته‌ها: {', '.join(_known_categories())}"
        )
        return
    if not context.args:
        scheduler.increment_rotation_index(order)

    status = await update.message.reply_text(
        f"دارم خبر جدید از دسته «{category}» را بررسی می‌کنم... ⏳"
    )
    try:
        result = await pipeline.process_latest_article(context, category, status)
        if result["success"]:
            kind = "بازنشر" if result.get("repost") else "خبر جدید"
            await status.edit_text(
                f"✅ {kind} منتشر شد.\nمنبع: {result['source']}\nدسته: {result['category']}"
            )
        elif result["reason"] == "busy":
            await status.edit_text("یک خبر دیگر در حال پردازش است؛ چند لحظه بعد دوباره امتحان کن.")
        elif result["reason"] == "no_article":
            await status.edit_text("خبر تازه‌ای پیدا نشد و بازنشر خودکار خاموش است.")
        else:
            await status.edit_text("منابع خبری در دسترس نبودند. بعداً دوباره امتحان کن.")
    except Exception as exc:
        logger.exception("خطا در /news: %s", exc)
        await status.edit_text(f"ارسال خبر با خطا متوقف شد:\n{exc}")


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != "private":
        await update.message.reply_text("لطفاً /start را در گفت‌وگوی خصوصی با ربات اجرا کن.")
        return
    status = await update.message.reply_text("شروع ربات برای ارسال اخبار... ⏳")
    order = scheduler.rotation_order()
    category = order[scheduler.read_rotation_index(order)]
    scheduler.increment_rotation_index(order)
    try:
        result = await pipeline.process_latest_article(context, category, status)
        if result["success"]:
            kind = "بازنشر" if result.get("repost") else "خبر جدید"
            await status.edit_text(
                f"✅ {kind} منتشر شد.\nمنبع: {result['source']}\nدسته: {result['category']}"
            )
        elif result["reason"] == "busy":
            await status.edit_text("یک خبر دیگر در حال پردازش است؛ بعداً دوباره امتحان کن.")
        else:
            await status.edit_text("فعلاً خبری برای پردازش پیدا نشد.")
    except Exception as exc:
        logger.exception("خطا در /start: %s", exc)
        await status.edit_text(f"ارسال خبر با خطا متوقف شد:\n{exc}")


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    status = scheduler.get_automation_status(context.application)
    order = scheduler.rotation_order()
    translator_on = models.translator_model is not None or models.mt5_model is not None or models.opus_model is not None
    text = (
        "وضعیت ربات\n\n"
        f"دستگاه: {models.DEVICE}\n"
        f"مترجم: {'فعال' if translator_on else 'غیرفعال'}\n"
        f"LLM محلی: {models.local_llm_name if models.local_llm_model is not None else 'غیرفعال'}\n"
        f"دسته بعدی: {order[scheduler.read_rotation_index(order)] if order else '-'}\n"
        f"اخبار ثبت‌شده: {db.count_sent_articles()}\n"
        f"انتشار خودکار: {'روشن' if status['enabled'] else 'خاموش'}\n"
        f"فاصله: {scheduler.saved_interval_minutes()} دقیقه\n\n"
        f"دریافت‌شده: {state.runtime_stats['received']} | بررسی‌شده: {state.runtime_stats['reviewed']} | تکراری: {state.runtime_stats['duplicates']}\n"
        f"صفحه موفق: {state.runtime_stats['page_ok']} | صفحه ناموفق: {state.runtime_stats['page_failed']} | استخراج متن: {state.runtime_stats['text_extractable']}\n"
        f"ترجمه موفق: {state.runtime_stats['translated']} (MT5: {state.runtime_stats['translation_mt5']} | OPUS: {state.runtime_stats['translation_opus']}) | "
        f"بازنویسی LLM: {state.runtime_stats['rewritten']} | انتشار: {state.runtime_stats['published']} | شکست: {state.runtime_stats['failed']} | خطا: {state.runtime_stats['errors']}\n"
        f"آخرین زمان پردازش: {state.runtime_stats.get('last_processing_seconds', 0)} ثانیه"
    )
    await update.message.reply_text(text)


async def auto_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != "private":
        await update.message.reply_text("لطفاً /auto را در گفت‌وگوی خصوصی اجرا کن.")
        return

    current = getattr(context.application, "vexar_auto_task", None)
    if current and not current.done():
        current.cancel()
        context.application.vexar_auto_task = None
        await update.message.reply_text("انتشار خودکار متوقف شد ⏸")
        return

    context.application.vexar_auto_task = asyncio.create_task(
        scheduler.automation_loop(context.application)
    )
    await update.message.reply_text(
        f"انتشار خودکار روشن شد ▶️\nهر {scheduler.saved_interval_minutes()} دقیقه منابع بررسی می‌شوند."
    )


async def post_init(application: Application):
    settings_store.apply_to_config()
    db.init_db()
    models.load_local_models()
    logger.info("%s | ربات با موفقیت راه‌اندازی شد", config.PROJECT_VERSION)


async def post_shutdown(application: Application):
    task = getattr(application, "vexar_auto_task", None)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    logger.info("ربات خاموش شد")


def main():
    if ApplicationBuilder is None or CommandHandler is None:
        raise RuntimeError("python-telegram-bot نصب نشده است؛ requirements.txt را نصب کنید.")
    settings_store.apply_to_config()
    if not config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN در فایل .env یا داشبورد تنظیم نشده است. توکن را در صفحه System وارد کن."
        )

    db.init_db()
    logger.info("%s | ربات خبری وکسار در حال اجراست", config.PROJECT_VERSION)
    app = (
        ApplicationBuilder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("news", news_cmd))
    app.add_handler(CommandHandler("auto", auto_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.run_polling(allowed_updates=Update.ALL_TYPES)
