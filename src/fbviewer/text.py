"""Facebook export JSON quirks: mojibake, timestamps, file kinds."""

from __future__ import annotations

import json
import posixpath
from typing import Any

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".3gp", ".mkv"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".amr"}

MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
    ".3gp": "video/3gpp",
    ".mkv": "video/x-matroska",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".json": "application/json",
    ".html": "text/html",
    ".txt": "text/plain",
}


def ext_of(path: str) -> str:
    return posixpath.splitext(path)[1].lower()


def kind_of(path: str) -> str:
    """'image' | 'video' | 'audio' | 'json' | 'other' by file extension."""
    e = ext_of(path)
    if e in IMAGE_EXT:
        return "image"
    if e in VIDEO_EXT:
        return "video"
    if e in AUDIO_EXT:
        return "audio"
    if e == ".json":
        return "json"
    return "other"


def mime_of(path: str) -> str:
    return MIME.get(ext_of(path), "application/octet-stream")


def fix_text(s: str) -> str:
    """Undo Facebook's mojibake: UTF-8 bytes escaped as if each byte were a Latin-1 char."""
    if not s or s.isascii():
        return s
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def fix_obj(o: Any) -> Any:
    if isinstance(o, str):
        return fix_text(o)
    if isinstance(o, list):
        return [fix_obj(x) for x in o]
    if isinstance(o, dict):
        return {fix_text(k): fix_obj(v) for k, v in o.items()}
    return o


def load_fb_json(data: bytes) -> Any:
    return fix_obj(json.loads(data))


def to_seconds(v: Any) -> float | None:
    """FB mixes seconds (creation_timestamp) and milliseconds (timestamp_ms). 0 = unknown."""
    if isinstance(v, bool) or not isinstance(v, int | float) or v <= 0:
        return None
    return v / 1000.0 if v > 1e11 else float(v)
