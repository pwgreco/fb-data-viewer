"""Phase 1: list containers and their entries into the files table, incrementally.

A container whose fingerprint (kind, size, mtime) is unchanged keeps its rows, and so
keeps the hashes the dedupe phase computed for it."""

from __future__ import annotations

import logging
import sqlite3
import zipfile
from pathlib import Path

from ..text import kind_of
from ..vfs import discover, iter_entries
from .progress import Progress

log = logging.getLogger("fbviewer")


def scan(conn: sqlite3.Connection, root: Path, progress: Progress) -> bool:
    """Returns True if any container was added, removed or changed."""
    found = {c.rel: c for c in discover(root)}
    existing = {r["rel"]: r for r in conn.execute("SELECT id, rel, fingerprint FROM containers")}
    changed = False
    for rel, row in existing.items():
        if rel not in found or found[rel].fingerprint != row["fingerprint"]:
            log.info("container removed or changed: %s", rel)
            conn.execute("DELETE FROM files WHERE container_id=?", (row["id"],))
            conn.execute("DELETE FROM containers WHERE id=?", (row["id"],))
            changed = True
    todo = [
        c
        for rel, c in found.items()
        if rel not in existing or existing[rel]["fingerprint"] != c.fingerprint
    ]
    progress.phase_("scan", len(todo))
    for c in todo:
        progress.detail = c.rel
        try:
            entries = list(iter_entries(root, c))
        except (zipfile.BadZipFile, OSError) as e:
            log.warning("skipping unreadable container %s: %s", c.rel, e)
            progress.step()
            continue
        cur = conn.execute(
            "INSERT INTO containers(rel, kind, fingerprint, mtime) VALUES (?,?,?,?)",
            (c.rel, c.kind, c.fingerprint, c.mtime),
        )
        cid = cur.lastrowid
        conn.executemany(
            "INSERT INTO files(container_id, path, member, size, mtime, crc, compress, kind)"
            " VALUES (?,?,?,?,?,?,?,?)",
            [
                (cid, e.path, e.member, e.size, e.mtime, e.crc, e.compress, kind_of(e.path))
                for e in entries
            ],
        )
        conn.commit()
        changed = True
        log.info("scanned %s: %d entries", c.rel, len(entries))
        progress.step()
    conn.commit()
    return changed
