from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from .config import BASE_DIR

# لاگ امن: توکن Telegram و رشته‌های مشابه هرگز نباید در فایل لاگ باقی بمانند.
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "vexar.log"
LOG_DIR.mkdir(parents=True, exist_ok=True)
TELEGRAM_TOKEN_PATTERN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")


def redact_secrets(value: object) -> str:
    text = str(value)
    current_token = os.getenv("BOT_TOKEN", "").strip()
    if current_token:
        text = text.replace(current_token, "[REDACTED_TELEGRAM_TOKEN]")
    return TELEGRAM_TOKEN_PATTERN.sub("[REDACTED_TELEGRAM_TOKEN]", text)


def sanitize_log_file(path: Path = LOG_FILE) -> None:
    """پاک‌سازی لاگ موجود از توکن‌های Telegram قبل از ادامه ثبت لاگ."""
    if not path.exists():
        return
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        cleaned = redact_secrets(raw)
        if cleaned != raw:
            path.write_text(cleaned, encoding="utf-8")
    except Exception:
        # شکست پاک‌سازی نباید باعث توقف برنامه شود؛ لاگ بعدی همچنان با Filter امن است.
        pass


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_secrets(record.getMessage())
        record.args = ()
        return True


sanitize_log_file()
file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
console_handler = logging.StreamHandler()
secret_filter = SecretRedactionFilter()
file_handler.addFilter(secret_filter)
console_handler.addFilter(secret_filter)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[console_handler, file_handler],
)
logger = logging.getLogger("vexar_news")
