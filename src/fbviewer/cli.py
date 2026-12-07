"""`fbv` command line: serve, index, status, dupes, combine, cache."""

from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser
from pathlib import Path

from .config import Library
from .index.progress import Progress


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return str(n)


def _watch(progress: Progress, stop: threading.Event) -> None:
    last = ""
    while not stop.wait(1.0):
        if progress.phase in ("dedupe", "combine") and progress.total:
            line = f"{progress.phase}: {_human(progress.done)} / {_human(progress.total)}"
        else:
            line = f"{progress.phase}: {progress.done}/{progress.total} {progress.detail[:60]}"
        if line != last:
            print(f"\r{line:<100}", end="", file=sys.stderr, flush=True)
            last = line
    print(file=sys.stderr)


def _with_progress(fn, progress: Progress):  # type: ignore[no-untyped-def]
    stop = threading.Event()
    t = threading.Thread(target=_watch, args=(progress, stop), daemon=True)
    t.start()
    try:
        return fn()
    finally:
        stop.set()
        t.join()


def cmd_index(a: argparse.Namespace) -> None:
    from .index.runner import run_index

    lib = Library.open(a.dir)
    p = Progress()
    stats = _with_progress(
        lambda: run_index(lib, p, rebuild=a.rebuild, make_thumbs=not a.no_thumbs), p
    )
    print(f"indexed {lib.root}")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print(f"log: {lib.log_path}")


def cmd_serve(a: argparse.Namespace) -> None:
    import uvicorn

    from .api.app import create_app

    lib = Library.open(a.dir, a.video_cache_gb)
    app = create_app(lib)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"fb-data-viewer: {lib.root}\n  open {url}  (indexing runs in the background)")
    if not a.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


def cmd_status(a: argparse.Namespace) -> None:
    from . import db
    from .api.status import counts
    from .index import dedupe

    lib = Library.open(a.dir)
    conn = db.init(lib.db_path)
    for k, v in counts(conn).items():
        print(f"{k:>16}: {v}")
    d = dedupe.summary(conn)
    print(
        f"{'duplicates':>16}: {d['redundant_files']} files in {d['groups']} groups "
        f"({_human(d['redundant_bytes'])})"
    )


def cmd_dupes(a: argparse.Namespace) -> None:
    from . import db
    from .index import dedupe

    lib = Library.open(a.dir)
    conn = db.init(lib.db_path)
    d = dedupe.summary(conn)
    print(
        f"{d['groups']} groups of identical files; {d['redundant_files']} redundant copies, "
        f"{_human(d['redundant_bytes'])} reclaimable"
    )
    if a.list:
        rows = conn.execute(
            "SELECT f.canonical_id, c.rel, f.path, f.size FROM files f"
            " JOIN containers c ON c.id = f.container_id"
            " WHERE f.canonical_id IN (SELECT canonical_id FROM files WHERE canonical_id != id)"
            " ORDER BY f.canonical_id, f.id"
        ).fetchall()
        group = None
        for r in rows:
            if r[0] != group:
                group = r[0]
                print(f"\n{_human(r[3])}")
            print(f"  {r[1]} :: {r[2]}")


def cmd_combine(a: argparse.Namespace) -> None:
    from .combine import CombineError, combine
    from .index.runner import run_index

    lib = Library.open(a.dir)
    p = Progress()
    _with_progress(lambda: run_index(lib, p, make_thumbs=False), p)
    p2 = Progress()
    try:
        result = _with_progress(
            lambda: combine(lib, Path(a.out), fix_dates=not a.no_fix_dates, progress=p2), p2
        )
    except CombineError as e:
        sys.exit(f"error: {e}")
    for k, v in result.items():
        print(f"  {k}: {v}")


def cmd_cache(a: argparse.Namespace) -> None:
    from .video_cache import VideoCache

    lib = Library.open(a.dir)
    n = VideoCache(lib.video_cache_dir, lib.video_cache_bytes).clear()
    print(f"removed {n} cached videos")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="fbv", description="Local viewer for a Facebook export.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="index if needed and open the viewer")
    s.add_argument("dir")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--video-cache-gb", type=float, default=None)
    s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("index", help="build or update the index")
    s.add_argument("dir")
    s.add_argument("--rebuild", action="store_true", help="discard the index and start over")
    s.add_argument("--no-thumbs", action="store_true")
    s.set_defaults(fn=cmd_index)

    s = sub.add_parser("status", help="show index counts")
    s.add_argument("dir")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("dupes", help="summarize exact duplicate files")
    s.add_argument("dir")
    s.add_argument("--list", action="store_true", help="list every duplicate group")
    s.set_defaults(fn=cmd_dupes)

    s = sub.add_parser("combine", help="write one merged, de-duplicated zip")
    s.add_argument("dir")
    s.add_argument("--out", required=True, help="output .zip (outside the data dir)")
    s.add_argument("--no-fix-dates", action="store_true", help="don't add missing EXIF dates")
    s.set_defaults(fn=cmd_combine)

    s = sub.add_parser("cache", help="manage the video cache")
    s.add_argument("action", choices=["clear"])
    s.add_argument("dir")
    s.set_defaults(fn=cmd_cache)

    a = ap.parse_args(argv)
    t0 = time.time()
    a.fn(a)
    if a.cmd not in ("serve",):
        print(f"({time.time() - t0:.1f}s)", file=sys.stderr)


if __name__ == "__main__":
    main()
