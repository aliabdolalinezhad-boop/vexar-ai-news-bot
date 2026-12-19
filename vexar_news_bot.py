"""Compatibility entry point for the Vexar news bot.

The code now lives in the ``vexar`` package. This module keeps the old
module-level API so the existing tests and scripts keep working.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import requests  # noqa: E402

from vexar import (  # noqa: E402
    config,
    db,
    models,
    pipeline,
    publisher,
    scheduler,
    sources,
    state,
    textproc,
)
from vexar.bot import (  # noqa: E402
    auto_cmd,
    main,
    news_cmd,
    post_init,
    post_shutdown,
    start_cmd,
    status_cmd,
)
from vexar.db import (  # noqa: E402
    already_sent,
    count_sent_articles,
    get_db_connection,
    init_db,
    mark_sent,
)
from vexar.logging_setup import (  # noqa: E402
    LOG_DIR,
    LOG_FILE,
    TELEGRAM_TOKEN_PATTERN,
    SecretRedactionFilter,
    logger,
    redact_secrets,
    sanitize_log_file,
)
from vexar.models import load_local_models  # noqa: E402

# Names that tests and scripts patch on this module. Reads and writes are
# forwarded to the module that owns the value.
_DELEGATES = {
    # config
    "BASE_DIR": config,
    "BOT_TOKEN": config,
    "CHANNEL_ID": config,
    "AUTO_INTERVAL_MINUTES": config,
    "MODEL_DIR": config,
    "MODEL_MT5_EN_FA": config,
    "MODEL_OPUS_EN_FA": config,
    "MODEL_LOCAL_LLM": config,
    "LOCAL_LLM_ENABLED": config,
    "ALLOW_REPOST": config,
    "RSS_FEEDS": config,
    "CATEGORIES": config,
    "PROJECT_VERSION": config,
    "ROTATION_FILE": config,
    "ROTATION_ORDER": config,
    "CATEGORY_TAGS": config,
    "HEADERS": config,
    "TERM_FIXES": config,
    # state
    "pipeline_lock": state,
    "runtime_stats": state,
    # db
    "DB_PATH": db,
    # sources
    "feedparser": sources,
    "fetch_article_page": sources,
    "fetch_rss_entries": sources,
    "entry_timestamp": sources,
    "entry_published_at": sources,
    "get_entry_id": sources,
    "extract_image_from_html": sources,
    "extract_image_from_entry": sources,
    "extract_text_from_html": sources,
    "summarize_text": sources,
    # text processing
    "translate_to_fa": textproc,
    "improve_with_llm": textproc,
    "has_persian_text": textproc,
    "normalize_fa_terms": textproc,
    "normalize_persian_text": textproc,
    # models
    "DEVICE": models,
    "mt5_tokenizer": models,
    "mt5_model": models,
    "opus_tokenizer": models,
    "opus_model": models,
    "local_llm_tokenizer": models,
    "local_llm_model": models,
    "local_llm_name": models,
    # pipeline and publisher
    "process_latest_article": pipeline,
    "select_new_entry": pipeline,
    "select_random_old_entry": pipeline,
    "build_caption": publisher,
    # scheduler
    "read_rotation_index": scheduler,
    "increment_rotation_index": scheduler,
    "get_automation_status": scheduler,
    "automation_loop": scheduler,
}


class _CompatModule(types.ModuleType):
    def __getattr__(self, name):
        owner = _DELEGATES.get(name)
        if owner is not None:
            return getattr(owner, name)
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        owner = _DELEGATES.get(name)
        if owner is not None:
            setattr(owner, name, value)
            return
        super().__setattr__(name, value)


def _current_module():
    """Return this module object, even when loaded by path without sys.modules."""
    if __name__ in sys.modules:
        return sys.modules[__name__]
    import gc

    for ref in gc.get_referrers(globals()):
        if isinstance(ref, types.ModuleType):
            sys.modules[__name__] = ref
            return ref
    return None


_current = _current_module()
if _current is not None:
    _current.__class__ = _CompatModule


if __name__ == "__main__":
    main()
