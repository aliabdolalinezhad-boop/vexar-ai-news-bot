from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN_PATTERN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")
TEXT_EXTENSIONS = {".py", ".md", ".txt", ".json", ".log", ".env", ".ini", ".cfg", ".yaml", ".yml"}
SKIP_DIRS = {".git", ".venv", "models", "__pycache__"}


def scan():
    findings = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        # .env is intentionally local-secret storage and is not part of the release ZIP.
        if path.name == ".env":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if TOKEN_PATTERN.search(text):
            findings.append(str(path.relative_to(ROOT)))
    return findings


if __name__ == "__main__":
    findings = scan()
    if findings:
        print("SECURITY AUDIT: FAIL")
        for item in findings:
            print(f"TOKEN-LIKE STRING: {item}")
        raise SystemExit(1)
    print("SECURITY AUDIT: PASS - no Telegram token-like strings found in release text files")
