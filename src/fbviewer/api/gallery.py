"""Gallery listing (offset paging over a known total, for a virtualized grid), month
buckets for the timeline scrubber, sources, and one item's full context."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from .state import get_conn

router = APIRouter(prefix="/api")

SOURCES = ("posts", "albums", "profile", "stories", "videos", "messages", "other")


def _filters(source: str | None, type_: str | None) -> tuple[str, list[Any]]:
    where, args = [], []
    if source:
        wanted = [s for s in source.split(",") if s in SOURCES]
        if wanted:
            where.append(f"source IN ({','.join('?' * len(wanted))})")
            args += wanted
    if type_ in ("image", "video"):
        where.append("kind = ?")
        args.append(type_)
    return ("WHERE " + " AND ".join(where)) if where else "", args


def _item(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": r["id"],
        "kind": r["kind"],
        "source": r["source"],
        "ts": r["ts"],
        "file_id": r["file_id"],
        "w": r["width"],
        "h": r["height"],
        "dups": r["dup_count"],
        "caption": r["caption"],
    }


@router.get("/gallery")
def gallery(
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    source: str | None = None,
    type: str | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    where, args = _filters(source, type)
    total = conn.execute(f"SELECT COUNT(*) FROM media {where}", args).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM media {where} ORDER BY sort_ts DESC, id DESC LIMIT ? OFFSET ?",
        [*args, limit, offset],
    ).fetchall()
    return {"total": total, "offset": offset, "items": [_item(r) for r in rows]}


@router.get("/gallery/timeline")
def timeline(
    source: str | None = None,
    type: str | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, Any]:
    where, args = _filters(source, type)
    rows = conn.execute(
        "SELECT CASE WHEN sort_ts > 0 THEN strftime('%Y-%m', sort_ts, 'unixepoch') END AS ym,"
        f" COUNT(*) AS n FROM media {where} GROUP BY ym ORDER BY ym IS NULL, ym DESC",
        args,
    ).fetchall()
    buckets, offset = [], 0
    for r in rows:
        buckets.append({"ym": r["ym"], "count": r["n"], "offset": offset})
        offset += r["n"]
    return {"total": offset, "buckets": buckets}


@router.get("/gallery/sources")
def sources(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT source, COUNT(*) AS n FROM media GROUP BY source").fetchall()
    counts = {r["source"]: r["n"] for r in rows}
    return [{"source": s, "count": counts[s]} for s in SOURCES if s in counts]


@router.get("/media/{media_id}")
def media_detail(media_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> dict[str, Any]:
    m = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    if m is None:
        raise HTTPException(404)
    out = _item(m)
    contexts = []
    for r in conn.execute(
        "SELECT * FROM media_refs WHERE media_id=? ORDER BY ts", (media_id,)
    ).fetchall():
        ctx: dict[str, Any] = {
            "source": r["source"],
            "type": r["context_type"],
            "caption": r["caption"],
            "ts": r["ts"],
        }
        if r["context_type"] == "message":
            msg = conn.execute(
                "SELECT m.id, m.sender, m.content, m.thread_id, t.title FROM messages m"
                " JOIN threads t ON t.id = m.thread_id WHERE m.id=?",
                (r["context_id"],),
            ).fetchone()
            if msg:
                ctx.update(
                    message_id=msg["id"],
                    thread_id=msg["thread_id"],
                    thread_title=msg["title"],
                    sender=msg["sender"],
                    text=msg["content"],
                )
        elif r["context_type"] == "post":
            p = conn.execute("SELECT * FROM posts WHERE id=?", (r["context_id"],)).fetchone()
            if p:
                ctx.update(post_id=p["id"], post_kind=p["kind"], title=p["title"], text=p["text"])
        elif r["context_type"] == "album":
            a = conn.execute("SELECT * FROM albums WHERE id=?", (r["context_id"],)).fetchone()
            if a:
                ctx.update(album=a["name"], text=a["description"])
        contexts.append(ctx)
    out["contexts"] = contexts
    out["locations"] = [
        {"container": r["rel"], "path": r["path"]}
        for r in conn.execute(
            "SELECT c.rel, f.path FROM files f JOIN containers c ON c.id = f.container_id"
            " WHERE f.canonical_id=? ORDER BY f.id",
            (m["file_id"],),
        )
    ]
    return out


def attachments_json(conn: sqlite3.Connection, extra: str | None) -> dict[str, Any]:
    """Decode a message's extra JSON and add media ids/mime types to its attachments."""
    if not extra:
        return {}
    data = json.loads(extra)
    from ..text import mime_of

    for a in data.get("attachments", []):
        fid = a.get("file")
        if fid is None:
            continue
        row = conn.execute(
            "SELECT f.path, m.id AS media_id FROM files f LEFT JOIN media m ON m.file_id = f.id"
            " WHERE f.id=?",
            (fid,),
        ).fetchone()
        if row:
            a["mime"] = mime_of(row["path"])
            a["name"] = row["path"].rsplit("/", 1)[-1]
            if row["media_id"] is not None:
                a["media_id"] = row["media_id"]
    return data
