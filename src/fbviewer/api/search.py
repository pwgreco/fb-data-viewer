"""Full-text search over messages, posts, comments, stories and video descriptions."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query

from .state import get_conn

router = APIRouter(prefix="/api")

KINDS = ("message", "post", "comment", "story", "video")
MARK_START, MARK_END = "\x02", "\x03"  # the frontend escapes HTML then swaps these in


def fts_query(q: str) -> str | None:
    """User text -> safe FTS5 query: every word must match, last one as a prefix."""
    words = re.findall(r"\w+", q)
    if not words:
        return None
    parts = [f'"{w}"' for w in words]
    parts[-1] += "*"
    return " ".join(parts)


def _day(s: str | None, end: bool = False) -> float | None:
    if not s:
        return None
    d = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=UTC)
    return d.timestamp() + (86400 if end else 0)


@router.get("/search")
def search(
    q: str,
    kind: str | None = None,
    person: str | None = None,
    date_from: str | None = Query(None, alias="from"),
    date_to: str | None = Query(None, alias="to"),
    sort: str = "relevance",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    match = fts_query(q)
    if match is None:
        return {"results": [], "has_more": False}
    where = ["search_fts MATCH ?"]
    args: list[Any] = [match]
    if kind in KINDS:
        where.append("kind = ?")
        args.append(kind)
    if person:
        where.append("person LIKE ?")
        args.append(f"%{person}%")
    if (t := _day(date_from)) is not None:
        where.append("ts >= ?")
        args.append(t)
    if (t := _day(date_to, end=True)) is not None:
        where.append("ts < ?")
        args.append(t)
    order = "ts DESC" if sort == "date" else "rank"
    rows = conn.execute(
        f"SELECT kind, ref_id, ts, person,"
        f" snippet(search_fts, 0, '{MARK_START}', '{MARK_END}', '…', 16) AS snip"
        f" FROM search_fts WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?",
        [*args, limit + 1, offset],
    ).fetchall()
    results = []
    for r in rows[:limit]:
        item: dict[str, Any] = {
            "kind": r["kind"],
            "id": r["ref_id"],
            "ts": r["ts"],
            "person": r["person"],
            "snippet": r["snip"],
        }
        if r["kind"] == "message":
            t = conn.execute(
                "SELECT t.id, t.title FROM messages m JOIN threads t ON t.id = m.thread_id"
                " WHERE m.id=?",
                (r["ref_id"],),
            ).fetchone()
            if t:
                item.update(thread_id=t["id"], thread_title=t["title"])
        else:
            media = conn.execute(
                "SELECT media_id FROM media_refs WHERE context_type='post' AND context_id=?"
                " LIMIT 8",
                (r["ref_id"],),
            ).fetchall()
            item["media"] = [m["media_id"] for m in media]
        results.append(item)
    return {"results": results, "has_more": len(rows) > limit}
