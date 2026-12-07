"""Phase 4: thumbnails (WebP, 480px box) plus image dimensions and EXIF capture dates.

Runs in the background after the index is usable; /thumb/{id} also generates a missing
thumbnail on demand, so the gallery works before this phase finishes."""

from __future__ import annotations

import calendar
import io
import logging
import os
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ..vfs import Reader
from .progress import Progress

log = logging.getLogger("fbviewer")
SIZE = (480, 480)
EXIF_IFD = 0x8769
DATETIME_ORIGINAL = 36867
DATETIME = 306


def thumb_path(thumbs_dir: Path, key: str) -> Path:
    return thumbs_dir / key[:2] / f"{key}.webp"


def exif_ts(img: Image.Image) -> float | None:
    try:
        exif = img.getexif()
        raw = exif.get_ifd(EXIF_IFD).get(DATETIME_ORIGINAL) or exif.get(DATETIME)
        if not raw:
            return None
        t = time.strptime(str(raw).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
        return float(calendar.timegm(t))
    except (ValueError, TypeError, KeyError, OSError):
        return None


def _save(img: Image.Image, out: Path) -> tuple[int, int]:
    img = ImageOps.exif_transpose(img)
    w, h = img.size
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    img.thumbnail(SIZE)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(f".{threading.get_ident()}.tmp")
    img.save(tmp, "WEBP", quality=72, method=4)
    os.replace(tmp, out)
    return w, h


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def video_frame(src: Path, tmp_dir: Path) -> Image.Image | None:
    out = tmp_dir / f"frame-{threading.get_ident()}.jpg"
    try:
        for seek in ("1", "0"):
            out.unlink(missing_ok=True)
            subprocess.run(
                [
                    _ffmpeg(),
                    "-v",
                    "error",
                    "-ss",
                    seek,
                    "-i",
                    str(src),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=min(960\\,iw):-2",
                    "-y",
                    str(out),
                ],
                capture_output=True,
                timeout=120,
                check=False,
            )
            if out.exists() and out.stat().st_size > 0:
                img = Image.open(out)
                img.load()
                return img
        return None
    finally:
        out.unlink(missing_ok=True)


def make_thumb(
    conn: sqlite3.Connection, reader: Reader, thumbs_dir: Path, tmp_dir: Path, media_id: int
) -> bool:
    """Generate one thumbnail and record the result. Returns True on success."""
    m = conn.execute(
        "SELECT m.id, m.kind, m.ts, m.thumb_key, m.thumb_file_id,"
        " f.member, f.kind AS fkind, c.kind AS ckind, c.rel"
        " FROM media m JOIN files f ON f.id = m.file_id"
        " JOIN containers c ON c.id = f.container_id WHERE m.id = ?",
        (media_id,),
    ).fetchone()
    if m is None:
        return False
    out = thumb_path(thumbs_dir, m["thumb_key"])
    w = h = None
    found_ts = None
    try:
        if m["kind"] == "image":
            img = Image.open(io.BytesIO(reader.read(m["ckind"], m["rel"], m["member"])))
            found_ts = exif_ts(img)
            w, h = _save(img, out)
        else:
            img = None
            if m["thumb_file_id"]:
                t = conn.execute(
                    "SELECT f.member, c.kind AS ckind, c.rel FROM files f"
                    " JOIN containers c ON c.id = f.container_id WHERE f.id=?",
                    (m["thumb_file_id"],),
                ).fetchone()
                if t:
                    img = Image.open(io.BytesIO(reader.read(t["ckind"], t["rel"], t["member"])))
            if img is None:
                span = reader.raw_span(m["ckind"], m["rel"], m["member"])
                if span and span[1] == 0:
                    img = video_frame(span[0], tmp_dir)
                else:
                    src = tmp_dir / f"video-{threading.get_ident()}"
                    try:
                        with (
                            reader.open(m["ckind"], m["rel"], m["member"]) as fin,
                            open(src, "wb") as fout,
                        ):
                            while chunk := fin.read(1 << 20):
                                fout.write(chunk)
                        img = video_frame(src, tmp_dir)
                    finally:
                        src.unlink(missing_ok=True)
            if img is None:
                raise ValueError("no frame")
            w, h = _save(img, out)
    except (UnidentifiedImageError, ValueError, OSError, subprocess.SubprocessError) as e:
        log.debug("thumbnail failed for media %s: %s", media_id, e)
        conn.execute("UPDATE media SET thumb_status=2 WHERE id=?", (media_id,))
        conn.commit()
        return False
    if found_ts and not m["ts"]:
        conn.execute("UPDATE media SET ts=?, sort_ts=? WHERE id=?", (found_ts, found_ts, media_id))
    conn.execute("UPDATE media SET thumb_status=1, width=?, height=? WHERE id=?", (w, h, media_id))
    conn.commit()
    return True


def generate_all(
    conn: sqlite3.Connection,
    reader: Reader,
    thumbs_dir: Path,
    tmp_dir: Path,
    progress: Progress,
    stop: threading.Event | None = None,
) -> int:
    ids = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM media WHERE thumb_status=0 ORDER BY sort_ts DESC, id DESC"
        )
    ]
    progress.phase_("thumbs", len(ids))
    made = 0
    for mid in ids:
        if stop is not None and stop.is_set():
            break
        made += make_thumb(conn, reader, thumbs_dir, tmp_dir, mid)
        progress.step()
    return made
