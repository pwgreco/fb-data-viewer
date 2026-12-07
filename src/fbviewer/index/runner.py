"""Runs the indexing phases in order. Used by the CLI and by the server's job thread."""

from __future__ import annotations

import logging
import threading
from typing import Any

from .. import db
from ..config import Library
from ..vfs import Reader
from . import build, dedupe, scan, thumbs
from .progress import Progress

log = logging.getLogger("fbviewer")


def setup_logging(lib: Library, verbose: bool = False) -> None:
    if any(getattr(h, "_fbv", False) for h in log.handlers):
        return
    fh = logging.FileHandler(lib.log_path, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    fh._fbv = True  # type: ignore[attr-defined]
    log.addHandler(fh)
    log.setLevel(logging.DEBUG if verbose else logging.INFO)


def run_index(
    lib: Library,
    progress: Progress | None = None,
    *,
    rebuild: bool = False,
    make_thumbs: bool = True,
    stop: threading.Event | None = None,
) -> dict[str, Any]:
    progress = progress or Progress()
    if not progress.running:
        progress.start()
    setup_logging(lib)
    if rebuild:
        for suffix in ("", "-wal", "-shm"):
            path = lib.db_path.with_name(lib.db_path.name + suffix)
            path.unlink(missing_ok=True)
    conn = db.init(lib.db_path)
    reader = Reader(lib.root)
    try:
        scan.scan(conn, lib.root, progress)
        dsig = dedupe.dedupe(conn, reader, progress)
        sig = build.files_signature(conn, dsig)
        stats: dict[str, Any] = {}
        if build.needs_build(conn, sig):
            stats = build.build(conn, reader, lib.thumbs_dir, progress, sig)
            log.info("built index: %s", stats)
        if make_thumbs:
            stats["thumbs_made"] = thumbs.generate_all(
                conn, reader, lib.thumbs_dir, lib.tmp_dir, progress, stop
            )
        stats["dupes"] = dedupe.summary(conn)
        progress.finish(**stats)
        return stats
    except Exception as e:
        log.exception("indexing failed")
        progress.finish(error=f"{type(e).__name__}: {e}")
        raise
    finally:
        reader.close()
        conn.close()
