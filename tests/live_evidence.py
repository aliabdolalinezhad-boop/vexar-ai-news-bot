from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def parse_args():
    p = argparse.ArgumentParser(description="Vexar real-environment evidence runner")
    p.add_argument("--category", default="gaming", choices=["gaming", "playstation", "pc", "hollywood", "all"])
    p.add_argument("--count", type=int, default=20, help="number of real news items to process (recommended: 20-30)")
    p.add_argument("--publish", action="store_true", help="publish to the configured Telegram channel")
    p.add_argument("--db", default=str(ROOT / "evidence" / "live_e2e.db"))
    return p.parse_args()


class CountingBot:
    def __init__(self, real_bot):
        self.real_bot = real_bot
        self.calls: list[dict] = []

    async def send_photo(self, *args, **kwargs):
        result = await self.real_bot.send_photo(*args, **kwargs)
        self.calls.append({
            "method": "send_photo",
            "chat_id": kwargs.get("chat_id", args[0] if args else None),
            "message_id": getattr(result, "message_id", None),
        })
        return result

    async def send_message(self, *args, **kwargs):
        result = await self.real_bot.send_message(*args, **kwargs)
        self.calls.append({
            "method": "send_message",
            "chat_id": kwargs.get("chat_id", args[0] if args else None),
            "message_id": getattr(result, "message_id", None),
        })
        return result

    def __getattr__(self, name):
        return getattr(self.real_bot, name)


async def main():
    args = parse_args()
    run_started = time.perf_counter()
    if args.count < 1 or args.count > 30:
        raise SystemExit("--count must be between 1 and 30")

    os.environ["DB_PATH"] = args.db
    os.environ["ALLOW_REPOST"] = "0"
    os.environ.setdefault("LOCAL_LLM_ENABLED", "1")

    import vexar_news_bot as botmod
    from telegram import Bot

    botmod.DB_PATH = Path(args.db)
    botmod.ALLOW_REPOST = False
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    if Path(args.db).exists():
        Path(args.db).unlink()
    botmod.init_db()
    botmod.runtime_stats.clear()
    botmod.load_local_models()

    if args.publish and not botmod.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN is missing. Put the real token only in .env and rerun with --publish.")

    sources = botmod.CATEGORIES[args.category]
    print(f"REAL RUN | category={args.category} | requested_count={args.count}")
    print(f"REAL RUN | sources={', '.join(sources)}")
    print("REAL RUN | fetching RSS...")
    entries = await asyncio.to_thread(botmod.fetch_rss_entries, sources)
    print(f"REAL RUN | RSS entries discovered={len(entries)}")
    if not entries:
        raise SystemExit("No RSS entries were received from the selected sources.")

    # Use distinct entries in a deterministic order so each first-run publication is auditable.
    selected = []
    seen = set()
    for source, entry in entries:
        key = (botmod.get_entry_id(entry), getattr(entry, "link", None))
        if key in seen:
            continue
        seen.add(key)
        selected.append((source, entry))
        if len(selected) >= args.count:
            break
    if not selected:
        raise SystemExit("Could not select any RSS entries.")

    # Capture real translation/LLM samples while leaving the production functions unchanged.
    try:
        from tests.system_info import collect_info
        system_info = collect_info()
    except Exception:
        system_info = {}

    evidence = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "run_duration_seconds": None,
        "system_info": system_info,
        "category": args.category,
        "sources": sources,
        "rss_entries_discovered": len(entries),
        "requested_count": args.count,
        "publish_mode": args.publish,
        "device": botmod.DEVICE,
        "models": {},
        "news": [],
        "duplicate": {},
        "natural_403_observed": False,
        "runtime_stats": {},
    }

    orig_translate = botmod.translate_to_fa
    orig_llm = botmod.improve_with_llm
    translation_samples = []
    llm_samples = []

    def traced_translate(text: str) -> str:
        out = orig_translate(text)
        if text and len(translation_samples) < 4:
            translation_samples.append({"english": text[:400], "persian": out[:600]})
        return out

    def traced_llm(*llm_args, **llm_kwargs):
        out = orig_llm(*llm_args, **llm_kwargs)
        if len(llm_samples) < 2:
            llm_samples.append({
                "title_fa_input": str(llm_args[2])[:500] if len(llm_args) > 2 else "",
                "body_fa_input": str(llm_args[3])[:800] if len(llm_args) > 3 else "",
                "title_fa_output": str(out[0])[:500],
                "body_fa_output": str(out[1])[:800],
            })
        return out

    botmod.translate_to_fa = traced_translate
    botmod.improve_with_llm = traced_llm

    class DryRunBot:
        def __init__(self):
            self.calls: list[dict] = []

        async def send_photo(self, *args, **kwargs):
            self.calls.append({"method": "send_photo", "chat_id": kwargs.get("chat_id", args[0] if args else None)})
            return SimpleNamespace(message_id=0)

        async def send_message(self, *args, **kwargs):
            self.calls.append({"method": "send_message", "chat_id": kwargs.get("chat_id", args[0] if args else None)})
            return SimpleNamespace(message_id=0)

    real_bot = Bot(token=botmod.BOT_TOKEN) if args.publish else None
    counting_bot = CountingBot(real_bot) if real_bot else DryRunBot()
    context = SimpleNamespace(bot=counting_bot)

    original_page_fetch = botmod.fetch_article_page
    observed_page_statuses = []

    def traced_page_fetch(url: str):
        try:
            return original_page_fetch(url)
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            observed_page_statuses.append(status)
            raise

    botmod.fetch_article_page = traced_page_fetch

    # Keep each selected real entry fixed for its own pipeline run.
    original_fetch = botmod.fetch_rss_entries
    results = []
    captured_captions = []
    original_build_caption = botmod.build_caption

    def traced_build_caption(*cap_args, **cap_kwargs):
        caption = original_build_caption(*cap_args, **cap_kwargs)
        if len(captured_captions) < 3:
            captured_captions.append({"title": str(cap_args[0])[:400], "caption": caption[:2000]})
        return caption

    botmod.build_caption = traced_build_caption

    for idx, pair in enumerate(selected, 1):
        botmod.fetch_rss_entries = lambda _sources, pair=pair: [pair]
        print(f"REAL RUN | processing {idx}/{len(selected)} | source={pair[0]} | title={getattr(pair[1], 'title', '')[:120]}")
        try:
            result = await botmod.process_latest_article(context, args.category, None)
            results.append({
                "index": idx,
                "source": pair[0],
                "entry_id": botmod.get_entry_id(pair[1]),
                "url": getattr(pair[1], "link", None),
                "title": getattr(pair[1], "title", None),
                "result": result,
            })
        except Exception as exc:
            results.append({
                "index": idx,
                "source": pair[0],
                "entry_id": botmod.get_entry_id(pair[1]),
                "url": getattr(pair[1], "link", None),
                "title": getattr(pair[1], "title", None),
                "result": {"success": False, "reason": "exception", "error": str(exc)},
            })
            botmod.runtime_stats["failed"] += 1
            botmod.runtime_stats["errors"] += 1

    # Duplicate proof: feed the first exact entry again. With ALLOW_REPOST=0 it must stop before Telegram send.
    first_pair = selected[0]
    calls_before_duplicate = len(counting_bot.calls) if counting_bot else 0
    botmod.fetch_rss_entries = lambda _sources, pair=first_pair: [pair]
    duplicate_result = await botmod.process_latest_article(context, args.category, None)
    calls_after_duplicate = len(counting_bot.calls) if counting_bot else 0

    botmod.fetch_rss_entries = original_fetch
    botmod.fetch_article_page = original_page_fetch
    botmod.build_caption = original_build_caption
    evidence["news"] = results
    evidence["translation_samples"] = translation_samples
    evidence["llm_samples"] = llm_samples
    evidence["caption_samples"] = captured_captions
    evidence["duplicate"] = {
        "result": duplicate_result,
        "telegram_calls_before": calls_before_duplicate,
        "telegram_calls_after": calls_after_duplicate,
        "second_publication_created": calls_after_duplicate > calls_before_duplicate,
    }

    if counting_bot:
        evidence["telegram"] = {
            "calls": counting_bot.calls,
            "call_count": len(counting_bot.calls),
        }
        # Never store token or message body in evidence.

    # Check whether any of the selected pages naturally produced 403.
    evidence["page_failure_statuses"] = observed_page_statuses
    evidence["natural_403_observed"] = 403 in observed_page_statuses

    evidence["runtime_stats"] = dict(botmod.runtime_stats)
    evidence["run_duration_seconds"] = round(time.perf_counter() - run_started, 2)
    evidence["models"] = {
        "device": botmod.DEVICE,
        "mt5_loaded": botmod.mt5_model is not None,
        "opus_loaded": botmod.opus_model is not None,
        "local_llm_loaded": botmod.local_llm_model is not None,
        "local_llm_name": botmod.local_llm_name,
        "ready_for_real_model_test": (botmod.mt5_model is not None or botmod.opus_model is not None) and botmod.local_llm_model is not None,
    }

    with sqlite3.connect(args.db) as conn:
        rows = conn.execute(
            "SELECT source, entry_id, title, url, fetched_at, published_at FROM articles ORDER BY rowid"
        ).fetchall()
    evidence["sqlite_rows"] = [list(row) for row in rows]

    out_dir = ROOT / "evidence" / "live"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "live_run_results.json"
    txt_path = out_dir / "live_run_results.txt"
    json_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    lines = [
        "Vexar REAL ENVIRONMENT EVIDENCE",
        f"timestamp_utc={evidence['timestamp_utc']}",
        f"category={args.category}",
        f"rss_entries_discovered={len(entries)}",
        f"requested_count={args.count}",
        f"publish_mode={args.publish}",
        f"device={botmod.DEVICE}",
        f"run_duration_seconds={evidence['run_duration_seconds']}",
        f"mt5_loaded={botmod.mt5_model is not None}",
        f"opus_loaded={botmod.opus_model is not None}",
        f"qwen_loaded={botmod.local_llm_model is not None}",
        f"model_test_ready={evidence['models']['ready_for_real_model_test']}",
        f"published={botmod.runtime_stats.get('published', 0)}",
        f"duplicates={botmod.runtime_stats.get('duplicates', 0)}",
        f"errors={botmod.runtime_stats.get('errors', 0)}",
        f"page_failed={botmod.runtime_stats.get('page_failed', 0)}",
        f"duplicate_reason={duplicate_result.get('reason') if isinstance(duplicate_result, dict) else ''}",
        f"duplicate_second_publication={evidence['duplicate']['second_publication_created']}",
        f"sqlite_rows={len(rows)}",
        "translation_samples=1+" if translation_samples else "translation_samples=0",
        "llm_samples=1+" if llm_samples else "llm_samples=0",
        "IMPORTANT: This file contains real target-environment results; it must not contain BOT_TOKEN.",
    ]
    txt_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"REAL RUN | published={botmod.runtime_stats.get('published', 0)} duplicates={botmod.runtime_stats.get('duplicates', 0)} errors={botmod.runtime_stats.get('errors', 0)}")
    print(f"REAL RUN | duplicate_second_publication={evidence['duplicate']['second_publication_created']}")
    print(f"REAL RUN | evidence={json_path}")
    if not args.publish:
        print("REAL RUN | Telegram publication was not requested. Use --publish for the actual Telegram test.")


if __name__ == "__main__":
    asyncio.run(main())
