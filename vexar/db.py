from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Optional

from . import config

DB_PATH = config.DB_PATH


# پایگاه داده

def get_db_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=30)


def init_db() -> None:
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                source TEXT,
                entry_id TEXT PRIMARY KEY,
                title TEXT,
                url TEXT,
                fetched_at TEXT,
                published_at TEXT
            )
            """
        )
        columns = {row[1] for row in conn.execute("PRAGMA table_info(articles)")}
        if "url" not in columns:
            conn.execute("ALTER TABLE articles ADD COLUMN url TEXT")
        if "published_at" not in columns:
            conn.execute("ALTER TABLE articles ADD COLUMN published_at TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_url ON articles(url)")
        conn.commit()


def already_sent(entry_id: Optional[str], url: Optional[str] = None) -> bool:
    with get_db_connection() as conn:
        if entry_id and url:
            row = conn.execute(
                "SELECT 1 FROM articles WHERE entry_id = ? OR url = ? LIMIT 1",
                (entry_id, url),
            ).fetchone()
        elif entry_id:
            row = conn.execute(
                "SELECT 1 FROM articles WHERE entry_id = ? LIMIT 1",
                (entry_id,),
            ).fetchone()
        elif url:
            row = conn.execute(
                "SELECT 1 FROM articles WHERE url = ? LIMIT 1",
                (url,),
            ).fetchone()
        else:
            row = None
    return row is not None


def mark_sent(
    entry_id: str,
    source: str,
    title: str,
    url: Optional[str] = None,
    published_at: Optional[str] = None,
) -> None:
    fetched_at = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        conn.execute(
            """
            INSERT INTO articles
                (source, entry_id, title, url, fetched_at, published_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(entry_id) DO UPDATE SET
                source = excluded.source,
                title = excluded.title,
                url = COALESCE(excluded.url, articles.url),
                published_at = COALESCE(excluded.published_at, articles.published_at)
            """,
            (source, entry_id, title, url, fetched_at, published_at),
        )
        conn.commit()


def count_sent_articles() -> int:
    with get_db_connection() as conn:
        row = conn.execute("SELECT COUNT(*) FROM articles").fetchone()
    return int(row[0] or 0)
