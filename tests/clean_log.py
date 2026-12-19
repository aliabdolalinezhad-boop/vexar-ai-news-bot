from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LOG_FILE = ROOT / "logs" / "vexar.log"
TOKEN_PATTERN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")


def clean_log(path: Path = LOG_FILE) -> bool:
    if not path.exists():
        print(f"No log found: {path}")
        return True
    raw = path.read_text(encoding="utf-8", errors="ignore")
    cleaned = TOKEN_PATTERN.sub("[REDACTED_TELEGRAM_TOKEN]", raw)
    path.write_text(cleaned, encoding="utf-8")
    print(f"Log cleaned: {path}")
    return raw == cleaned or "[REDACTED_TELEGRAM_TOKEN]" in cleaned


if __name__ == "__main__":
    raise SystemExit(0 if clean_log() else 1)
