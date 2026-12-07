"""SQLite access. One connection per thread/request; WAL lets readers run during indexing."""

from __future__ import annotations

import sqlite3
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = "1"

DERIVED_TABLES = ("media_refs", "media", "messages", "threads", "posts", "albums", "search_fts")


def connect(path: Path) -> sqlite3.Connection:
    # FastAPI may open a request's connection (in its dependency) on one worker thread and
    # use it in the endpoint on another. Each connection still serves one request at a time.
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init(path: Path) -> sqlite3.Connection:
    """Open the index, creating it, or rebuilding it if the schema version changed."""
    if path.exists():
        conn = connect(path)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        except sqlite3.DatabaseError:
            row = None
        if row and row[0] == SCHEMA_VERSION:
            return conn
        conn.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)
    conn = connect(path)
    conn.executescript(resources.files("fbviewer").joinpath("schema.sql").read_text())
    set_meta(conn, "schema_version", SCHEMA_VERSION)
    conn.commit()
    return conn


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
