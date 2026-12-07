"""Phase 2: find byte-identical files and pick one canonical copy of each.

Only files whose size collides with another file's can be duplicates, and among zip
entries only those whose CRC32 also matches (or whose partner has no CRC, i.e. a loose
file). Just those get SHA-256 hashed, which avoids reading most of a 50 GB export."""

from __future__ import annotations

import hashlib
import logging
import sqlite3
from collections import Counter, defaultdict

from ..vfs import Reader
from .progress import Progress

log = logging.getLogger("fbviewer")
CHUNK = 1 << 20


def candidates(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    rows = conn.execute(
        "SELECT f.id, f.size, f.crc, f.sha256, f.member, c.kind AS ckind, c.rel"
        " FROM files f JOIN containers c ON c.id = f.container_id"
        " WHERE f.size > 0 AND f.size IN"
        "   (SELECT size FROM files WHERE size > 0 GROUP BY size HAVING COUNT(*) > 1)"
    ).fetchall()
    groups: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        groups[r["size"]].append(r)
    todo = []
    for members in groups.values():
        crcs = Counter(r["crc"] for r in members if r["crc"] is not None)
        no_crc = sum(1 for r in members if r["crc"] is None)
        for r in members:
            if r["sha256"] is not None:
                continue
            if r["crc"] is None or crcs[r["crc"]] > 1 or no_crc > 0:
                todo.append(r)
    return todo


def dedupe(conn: sqlite3.Connection, reader: Reader, progress: Progress) -> str:
    """Hash candidates, then set canonical_id. Returns a signature of the duplicate
    assignment so the parse phase knows whether it must rebuild."""
    todo = candidates(conn)
    progress.phase_("dedupe", sum(r["size"] for r in todo), f"{len(todo)} files to hash")
    for i, r in enumerate(todo):
        h = hashlib.sha256()
        try:
            with reader.open(r["ckind"], r["rel"], r["member"]) as f:
                while chunk := f.read(CHUNK):
                    h.update(chunk)
                    progress.step(len(chunk))
        except Exception as e:  # corrupt entry: leave unhashed, treat as unique
            log.warning("cannot hash %s:%s: %s", r["rel"], r["member"], e)
            continue
        conn.execute("UPDATE files SET sha256=? WHERE id=?", (h.hexdigest(), r["id"]))
        if i % 200 == 0:
            conn.commit()
    conn.execute("UPDATE files SET canonical_id = id")
    conn.execute(
        "UPDATE files SET canonical_id ="
        " (SELECT MIN(f2.id) FROM files f2 WHERE f2.sha256 = files.sha256)"
        " WHERE sha256 IS NOT NULL"
    )
    conn.commit()
    sig = hashlib.sha1()
    for row in conn.execute(
        "SELECT id, canonical_id FROM files WHERE canonical_id != id ORDER BY id"
    ):
        sig.update(f"{row[0]}:{row[1]};".encode())
    return sig.hexdigest()


def summary(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        "SELECT COUNT(DISTINCT canonical_id) AS groups, COUNT(*) AS redundant,"
        " COALESCE(SUM(size), 0) AS bytes FROM files WHERE canonical_id != id"
    ).fetchone()
    return {
        "groups": row["groups"],
        "redundant_files": row["redundant"],
        "redundant_bytes": row["bytes"],
    }
