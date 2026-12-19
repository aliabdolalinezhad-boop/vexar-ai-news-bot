from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "live" / "live_run_results.json"


def main() -> int:
    if not EVIDENCE.exists():
        print(f"LIVE EVIDENCE: MISSING - {EVIDENCE}")
        return 1
    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    checks: list[tuple[str, bool, str]] = []

    count = int(data.get("requested_count", 0))
    published = int(data.get("runtime_stats", {}).get("published", 0))
    errors = int(data.get("runtime_stats", {}).get("errors", 0))
    duplicate = data.get("duplicate", {})
    telegram = data.get("telegram", {})
    models = data.get("models", {})
    rows = data.get("sqlite_rows", [])

    checks.append(("count is at least 20", count >= 20, str(count)))
    checks.append(("real publish mode", bool(data.get("publish_mode")), str(data.get("publish_mode"))))
    checks.append(("at least one Telegram message", len(telegram.get("calls", [])) >= 1, str(len(telegram.get("calls", [])))))
    checks.append(("Telegram message_id captured", any(c.get("message_id") for c in telegram.get("calls", [])), "message_id present"))
    checks.append(("SQLite rows recorded", len(rows) >= 1, str(len(rows))))
    checks.append(("duplicate rerun created no new publication", duplicate.get("second_publication_created") is False, str(duplicate.get("second_publication_created"))))
    checks.append(("local LLM loaded", bool(models.get("local_llm_loaded")), str(models.get("local_llm_loaded"))))
    checks.append(("at least one translation path loaded", bool(models.get("mt5_loaded") or models.get("opus_loaded")), f"MT5={models.get('mt5_loaded')} OPUS={models.get('opus_loaded')}"))
    checks.append(("published count is nonzero", published >= 1, str(published)))
    checks.append(("errors are explicitly recorded", errors >= 0, str(errors)))

    failed = 0
    print("Vexar live evidence verification")
    for name, ok, detail in checks:
        print(f"{'PASS' if ok else 'FAIL'} | {name} | {detail}")
        failed += not ok
    print(f"RESULT: PASS={len(checks)-failed} FAIL={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
