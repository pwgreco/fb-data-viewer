"""Messenger threads and windowed message paging (older / newer / around a message)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import get_meta
from .gallery import attachments_json
from .state import get_conn

router = APIRouter(prefix="/api")


def _thread(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": r["id"],
        "title": r["title"],
        "folder": r["folder"],
        "participants": json.loads(r["participants"]),
        "count": r["message_count"],
        "first_ts": r["first_ts"],
        "last_ts": r["last_ts"],
    }


@router.get("/threads")
def threads(conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM threads ORDER BY last_ts DESC").fetchall()
    return {"owner": get_meta(conn, "owner_name"), "threads": [_thread(r) for r in rows]}


@router.get("/threads/{thread_id}")
def thread(thread_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, Any]:
    r = conn.execute("SELECT * FROM threads WHERE id=?", (thread_id,)).fetchone()
    if r is None:
        raise HTTPException(404)
    return {**_thread(r), "owner": get_meta(conn, "owner_name")}


def _msg(conn: sqlite3.Connection, r: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": r["id"],
        "ts": r["ts"],
        "sender": r["sender"],
        "content": r["content"],
        **attachments_json(conn, r["extra"]),
    }


@router.get("/threads/{thread_id}/messages")
def messages(
    thread_id: int,
    before: int | None = None,
    after: int | None = None,
    around: int | None = None,
    limit: int = Query(80, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    """Messages oldest-first. Default: the newest page. Message ids increase with time
    within a thread, so id comparisons are time comparisons."""
    q = "SELECT * FROM messages WHERE thread_id=?"
    if around is not None:
        half = limit // 2
        older = conn.execute(
            f"{q} AND id < ? ORDER BY id DESC LIMIT ?", (thread_id, around, half)
        ).fetchall()
        newer = conn.execute(
            f"{q} AND id >= ? ORDER BY id LIMIT ?", (thread_id, around, limit - half)
        ).fetchall()
        rows = [*older[::-1], *newer]
    elif after is not None:
        rows = conn.execute(
            f"{q} AND id > ? ORDER BY id LIMIT ?", (thread_id, after, limit)
        ).fetchall()
    else:
        args: list[Any] = [thread_id]
        cond = ""
        if before is not None:
            cond = " AND id < ?"
            args.append(before)
        rows = conn.execute(f"{q}{cond} ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()[::-1]
    has_older = has_newer = False
    if rows:
        has_older = (
            conn.execute(f"{q} AND id < ? LIMIT 1", (thread_id, rows[0]["id"])).fetchone()
            is not None
        )
        has_newer = (
            conn.execute(f"{q} AND id > ? LIMIT 1", (thread_id, rows[-1]["id"])).fetchone()
            is not None
        )
    return {
        "messages": [_msg(conn, r) for r in rows],
        "has_older": has_older,
        "has_newer": has_newer,
    }
