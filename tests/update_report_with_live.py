from __future__ import annotations

import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "live" / "live_run_results.json"


def _report_path() -> Path:
    """Path to the professor report DOCX used during local runs.
    This file is a university submission artifact and is not part of
    this repository; it may exist on the local disk when a user runs
    this helper manually. Returns the path regardless of whether the
    file is present."""
    # University submission artifact (DOCX). Not part of this repo.
    # Local path only; file may exist on disk when the user runs this helper.
    return ROOT / "report.docx"


def add_before(target, text: str, bold: bool = False, size: int | None = None):
    p = target.insert_paragraph_before(text)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if p.runs:
        p.runs[0].bold = bold
        if size:
            p.runs[0].font.size = Pt(size)
    return p


def add_table_before(doc, target, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    for i, value in enumerate(headers):
        table.rows[0].cells[i].text = str(value)
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value)
    # Move table immediately before the target paragraph.
    target._p.addprevious(table._tbl)
    return table


def main() -> int:
    if not EVIDENCE.exists():
        print(f"Missing live evidence: {EVIDENCE}")
        print("Run: python tests/live_evidence.py --category gaming --count 20 --publish")
        return 1

    report = _report_path()
    if not report.exists():
        print(f"Report DOCX not found: {report}; skipping live-report update.")
        return 0

    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    doc = Document(report)
    target = next((p for p in doc.paragraphs if p.text.strip().startswith("فصل ۵-")), None)
    if target is None:
        raise RuntimeError("Could not locate Chapter 5 heading")

    # Remove a previously generated live-evidence block using explicit markers.
    # Do NOT search/remove plain heading text because the same phrase may appear in the TOC.
    marker_begin = "[[LIVE_EVIDENCE_BEGIN]]"
    marker_end = "[[LIVE_EVIDENCE_END]]"
    paragraphs = list(doc.paragraphs)
    begin_idx = next((i for i, p in enumerate(paragraphs) if p.text.strip() == marker_begin), None)
    end_idx = None
    if begin_idx is not None:
        end_idx = next((i for i in range(begin_idx + 1, len(paragraphs)) if paragraphs[i].text.strip() == marker_end), None)
        if end_idx is not None:
            for p in paragraphs[begin_idx:end_idx + 1]:
                parent = p._element.getparent()
                if parent is not None:
                    parent.remove(p._element)

    stats = data.get("runtime_stats", {})
    models = data.get("models", {})
    dup = data.get("duplicate", {})
    telegram = data.get("telegram", {})
    rows = data.get("sqlite_rows", [])
    count = data.get("requested_count", 0)
    published = stats.get("published", 0)
    duplicates = stats.get("duplicates", 0)
    errors = stats.get("errors", 0)
    failed = stats.get("failed", 0)
    page_ok = stats.get("page_ok", 0)
    page_failed = stats.get("page_failed", 0)
    translated = stats.get("translated", 0)
    rewritten = stats.get("rewritten", 0)
    message_ids = [c.get("message_id") for c in telegram.get("calls", []) if c.get("message_id")]

    live_lines = []
    live_lines.append((marker_begin, False, None))
    live_lines.append(("نتایج اجرای زنده نسخه نهایی", True, 14))
    live_lines.append((f"این بخش بر اساس اجرای واقعی نسخه نهایی در تاریخ {data.get('timestamp_utc','')} و با تعداد {count} خبر تولید شده است.", False, None))
    live_lines.append((f"منابع اجرا: {', '.join(data.get('sources', []))}", False, None))
    live_lines.append((f"مدل‌ها: MT5={models.get('mt5_loaded')} | OPUS={models.get('opus_loaded')} | Qwen={models.get('local_llm_loaded')} | دستگاه={models.get('device')}", False, None))
    live_lines.append(("هیچ Token، کلید دسترسی یا اطلاعات محرمانه‌ای از محیط اجرا در این بخش ذخیره نمی‌شود.", False, None))

    # Build all evidence lines first; insertion is reversed because each paragraph is inserted before target.
    evidence_lines = list(live_lines)

    metric_rows = [
        ["اخبار مورد آزمون", count, "تعداد انتخاب‌شده از RSS واقعی"],
        ["صفحه موفق", page_ok, "تعداد fetch موفق صفحه"],
        ["صفحه ناموفق", page_failed, "تعداد خطاهای دریافت صفحه"],
        ["ترجمه موفق", translated, "تعداد خبر با خروجی ترجمه معتبر"],
        ["بازنویسی LLM", rewritten, "تعداد خبر با بازنویسی موفق"],
        ["انتشار", published, "تعداد انتشار ثبت‌شده در Pipeline"],
        ["تکراری", duplicates, "موارد ردشده به‌عنوان duplicate"],
        ["شکست", failed, "موارد شکست Pipeline"],
        ["خطا", errors, "خطاهای ثبت‌شده"],
        ["رکورد SQLite", len(rows), "تعداد رکوردهای دیتابیس اجرای زنده"],
    ]

    # Tables are handled separately; anchor paragraphs keep the section together.
    evidence_lines.append((f"آزمون Duplicate: نتیجه اجرای دوم = {dup.get('result')}؛ انتشار دوم = {dup.get('second_publication_created')}؛ تعداد message_idهای ثبت‌شده = {len(message_ids)}.", False, None))
    if message_ids:
        evidence_lines.append(("Message IDهای واقعی Telegram (نمونه): " + ", ".join(map(str, message_ids[:10])), False, None))

    for sample in data.get("translation_samples", [])[:2]:
        evidence_lines.append(("نمونه واقعی ترجمه - English: " + str(sample.get("english", ""))[:500], False, None))
        evidence_lines.append(("نمونه واقعی ترجمه - Persian: " + str(sample.get("persian", ""))[:700], False, None))
    for sample in data.get("llm_samples", [])[:1]:
        evidence_lines.append(("نمونه واقعی بازنویسی Qwen - Title: " + str(sample.get("title_fa_output", ""))[:500], False, None))
        evidence_lines.append(("نمونه واقعی بازنویسی Qwen - Body: " + str(sample.get("body_fa_output", ""))[:900], False, None))
    if rows:
        r = rows[0]
        evidence_lines.append((f"نمونه واقعی SQLite: source={r[0]} | entry_id={r[1]} | title={r[2]} | url={r[3]} | fetched_at={r[4]} | published_at={r[5]}", False, None))

    evidence_lines.append((marker_end, False, None))

    for text, bold, size in reversed(evidence_lines):
        add_before(target, text, bold=bold, size=size)

    table = add_table_before(doc, target, ["شاخص", "نتیجه واقعی", "توضیح"], metric_rows)

    doc.save(report)
    print(f"Updated report from live evidence: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
