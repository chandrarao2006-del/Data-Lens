from contextlib import contextmanager
import sqlite3
from typing import Iterator

from app.core.config import get_settings


def init_db() -> None:
    """Initialize SQLite metadata tables for sessions and saved dataset references."""
    db_path = get_settings().resolved_db_path
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                is_saved INTEGER NOT NULL DEFAULT 0,
                settings_json TEXT NOT NULL DEFAULT '{}'
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_datasets (
                dataset_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                table_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()


@contextmanager
def get_db_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured with Row factory."""
    db_path = get_settings().resolved_db_path
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()
