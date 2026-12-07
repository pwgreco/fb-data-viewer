"""Write one organized zip: Facebook's own folder tree, all parts merged, exact
duplicates left out.

- Media is stored (no recompression); JSON/text is deflated.
- Each entry's zip date is the FB date for media (else the original entry date).
- JPEGs that lack EXIF DateTimeOriginal get it from the FB date (lossless insert).
- A duplicate removed at path B (its bytes kept at path A) is recorded in
  fbviewer_dedupe_map.json, so JSON that references B still resolves when the combined
  zip is indexed.
- Same path with *different* bytes in several containers: the newest container's copy is
  kept and the others are listed in combine_report.txt.
"""

from __future__ import annotations

import io
import json
import logging
import os
import shutil
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import piexif

from . import db
from .config import Library
from .index import build
from .index.progress import Progress
from .text import ext_of
from .vfs import DEDUPE_MAP, Reader

log = logging.getLogger("fbviewer")
REPORT = "combine_report.txt"
STORED_KINDS = {"image", "video", "audio"}


class CombineError(Exception):
    pass


def add_exif_date(data: bytes, ts: float) -> bytes | None:
    """JPEG bytes with DateTimeOriginal set, or None if it already has one / can't be done."""
    try:
        exif = piexif.load(data)
        if exif.get("Exif", {}).get(piexif.ExifIFD.DateTimeOriginal):
            return None
        stamp = time.strftime("%Y:%m:%d %H:%M:%S", time.gmtime(ts)).encode()
        exif.setdefault("Exif", {})[piexif.ExifIFD.DateTimeOriginal] = stamp
        exif["Exif"].setdefault(piexif.ExifIFD.DateTimeDigitized, stamp)
        exif.pop("thumbnail", None)
        exif.pop("1st", None)
        out = io.BytesIO()
        piexif.insert(piexif.dump(exif), data, out)
        return out.getvalue()
    except Exception as e:  # malformed EXIF: copy the file unchanged
        log.debug("exif insert failed: %s", e)
        return None


def zip_date(ts: float | None) -> tuple[int, int, int, int, int, int]:
    if not ts:
        return (1980, 1, 1, 0, 0, 0)
    d = datetime.fromtimestamp(ts, UTC)
    if d.year < 1980:
        return (1980, 1, 1, 0, 0, 0)
    return (d.year, d.month, d.day, d.hour, d.minute, d.second)


def combine(
    lib: Library, out: Path, *, fix_dates: bool = True, progress: Progress | None = None
) -> dict[str, Any]:
    progress = progress or Progress()
    out = out.expanduser().resolve()
    if out.is_relative_to(lib.root):
        raise CombineError(
            f"write the combined zip outside the data directory ({lib.root}); otherwise it "
            "would be indexed alongside the parts it was built from"
        )
    if out.exists():
        raise CombineError(f"{out} already exists")
    conn = db.init(lib.db_path)
    reader = Reader(lib.root)
    try:
        if not conn.execute("SELECT 1 FROM containers LIMIT 1").fetchone():
            raise CombineError("nothing indexed yet: run `fbv index` first")
        by_id, winners = build.load_files(conn)
        sizes = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT id, size, mtime FROM files")}
        media_ts = {
            r[0]: r[1] for r in conn.execute("SELECT file_id, ts FROM media WHERE ts IS NOT NULL")
        }

        old_map: dict[str, str] = {}
        if DEDUPE_MAP in winners:  # combining an already-combined archive: carry its map
            w = winners[DEDUPE_MAP]
            old_map = json.loads(reader.read(w.ckind, w.rel, w.member))

        # One copy per distinct content. Keep the canonical file's own path when it is a
        # path winner (it was seen first), otherwise the first path alphabetically.
        candidates = sorted(
            (f for p, f in winners.items() if p not in (DEDUPE_MAP, REPORT)),
            key=lambda f: (f.id != f.canonical_id, f.path),
        )
        kept_at: dict[int, str] = {}
        dedupe_map: dict[str, str] = {}
        plan: list[build.FileRow] = []
        for f in candidates:
            if f.canonical_id in kept_at:
                dedupe_map[f.path] = kept_at[f.canonical_id]
                continue
            kept_at[f.canonical_id] = f.path
            plan.append(f)
        plan.sort(key=lambda f: f.path)
        for removed, kept in old_map.items():
            if removed not in winners and kept in winners:
                dedupe_map[removed] = dedupe_map.get(kept, kept)

        conflicts = []
        same_path_copies = 0  # identical copies at the same path in several containers
        for f in by_id.values():
            w = winners[f.path]
            if f.id == w.id:
                continue
            if f.canonical_id == w.canonical_id:
                same_path_copies += 1
            else:
                conflicts.append(f"{f.path}: kept {w.rel}, dropped differing copy in {f.rel}")
        skipped = same_path_copies + len(
            [p for p in dedupe_map if p in winners]  # carried-over map entries aren't new
        )

        total = sum(sizes[f.id][0] for f in plan)
        out.parent.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(out.parent).free
        if free < total * 1.02 + 64 * 1024**2:
            raise CombineError(
                f"not enough free space in {out.parent}: need ~{total / 1024**3:.1f} GB, "
                f"have {free / 1024**3:.1f} GB"
            )

        progress.phase_("combine", total, str(out))
        partial = out.with_name(out.name + ".partial")
        dated = 0
        try:
            with zipfile.ZipFile(partial, "w", allowZip64=True) as zf:
                for f in plan:
                    size, mtime = sizes[f.id]
                    ts = media_ts.get(f.canonical_id)
                    zi = zipfile.ZipInfo(f.path, zip_date(ts or mtime))
                    zi.compress_type = (
                        zipfile.ZIP_STORED if f.kind in STORED_KINDS else zipfile.ZIP_DEFLATED
                    )
                    zi.external_attr = 0o644 << 16
                    data = None
                    if fix_dates and ts and ext_of(f.path) in (".jpg", ".jpeg"):
                        data = add_exif_date(reader.read(f.ckind, f.rel, f.member), ts)
                    if data is not None:
                        zf.writestr(zi, data)
                        dated += 1
                    else:
                        zi.file_size = size
                        with (
                            reader.open(f.ckind, f.rel, f.member) as src,
                            zf.open(zi, "w", force_zip64=size > 2**31) as dst,
                        ):
                            shutil.copyfileobj(src, dst, 1 << 20)
                    progress.step(size)
                if dedupe_map:
                    zf.writestr(
                        DEDUPE_MAP,
                        json.dumps(dedupe_map, indent=1, sort_keys=True),
                        compress_type=zipfile.ZIP_DEFLATED,
                    )
                report = [
                    f"files written: {len(plan)}",
                    f"duplicate copies left out: {skipped}",
                    f"JPEGs given an EXIF date: {dated}",
                    f"path conflicts: {len(conflicts)}",
                    *conflicts,
                ]
                zf.writestr(REPORT, "\n".join(report) + "\n", compress_type=zipfile.ZIP_DEFLATED)
            os.replace(partial, out)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        result = {
            "out": str(out),
            "files": len(plan),
            "duplicates_skipped": skipped,
            "exif_dates_added": dated,
            "conflicts": len(conflicts),
            "bytes": out.stat().st_size,
        }
        log.info("combined archive written: %s", result)
        return result
    finally:
        reader.close()
        conn.close()
