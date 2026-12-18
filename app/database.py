import os
import sqlite3
from collections.abc import Iterator

DB_PATH = os.getenv("DB_PATH", "links.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    short_code       TEXT    NOT NULL UNIQUE,
    original_url     TEXT    NOT NULL,
    created_at       TEXT    NOT NULL,
    click_count      INTEGER NOT NULL DEFAULT 0,
    last_accessed_at TEXT
);
CREATE TABLE IF NOT EXISTS visits (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    link_id    INTEGER NOT NULL REFERENCES links(id) ON DELETE CASCADE,
    visited_at TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visits_link ON visits(link_id, visited_at DESC);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")  # concurrent reads during writes
        conn.executescript(SCHEMA)


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
