from __future__ import annotations

import asyncio
from typing import Any

from . import config, pipeline, settings_store, state
from .logging_setup import logger


# وضعیت و اجرای اصلی

def rotation_order() -> list[str]:
    order = settings_store.category_ids()
    return order or list(config.ROTATION_ORDER)


def read_rotation_index(order: list[str] | None = None) -> int:
    names = order or rotation_order()
    try:
        if not config.ROTATION_FILE.exists():
            config.ROTATION_FILE.write_text("0", encoding="utf-8")
            return 0
        if not names:
            return 0
        return int(config.ROTATION_FILE.read_text(encoding="utf-8").strip()) % len(names)
    except Exception:
        return 0


def increment_rotation_index(order: list[str] | None = None) -> None:
    names = order or rotation_order()
    if not names:
        return
    config.ROTATION_FILE.write_text(
        str((read_rotation_index(names) + 1) % len(names)), encoding="utf-8"
    )


def saved_interval_minutes() -> int:
    settings = settings_store.load_settings()
    schedule = settings.get("schedule") or {}
    try:
        interval = int(schedule.get("interval_minutes") or config.AUTO_INTERVAL_MINUTES)
    except (TypeError, ValueError):
        interval = config.AUTO_INTERVAL_MINUTES
    return max(5, interval)


def get_automation_status(application: Any):
    task = getattr(application, "vexar_auto_task", None)
    return {"enabled": bool(task and not task.done())}


async def automation_loop(application: Any):
    while True:
        try:
            # Read the saved schedule on every cycle so dashboard changes apply.
            interval = saved_interval_minutes()
            settings_store.apply_to_config()
            await asyncio.sleep(interval * 60)
            order = rotation_order()
            if not order:
                continue
            category = order[read_rotation_index(order)]
            increment_rotation_index(order)
            context = type("AutoContext", (), {"bot": application.bot})()
            result = await pipeline.process_latest_article(context, category)
            logger.info("اجرای خودکار %s شد: %s", "موفق" if result.get("success") else "ناموفق", category)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            state.runtime_stats["errors"] += 1
            logger.exception("خطا در اجرای خودکار: %s", exc)
