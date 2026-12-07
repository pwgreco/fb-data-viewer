"""Helpers shared by parsers: finding media dicts and their timestamps."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, TypeGuard

from ...text import kind_of, to_seconds
from ..model import MediaRef


def is_local_uri(uri: Any) -> TypeGuard[str]:
    return isinstance(uri, str) and bool(uri) and "://" not in uri


def media_ts(m: dict[str, Any]) -> float | None:
    """Prefer the EXIF capture time FB sometimes includes, else creation_timestamp."""
    meta = m.get("media_metadata") or {}
    for key in ("photo_metadata", "video_metadata"):
        for ex in (meta.get(key) or {}).get("exif_data") or []:
            if isinstance(ex, dict):
                t = to_seconds(ex.get("taken_timestamp"))
                if t:
                    return t
    return to_seconds(m.get("creation_timestamp")) or to_seconds(m.get("timestamp"))


def media_ref(m: dict[str, Any], fallback_ts: float | None = None) -> MediaRef | None:
    uri = m.get("uri")
    if not is_local_uri(uri) or kind_of(uri) not in ("image", "video"):
        return None
    thumb = (m.get("thumbnail") or {}).get("uri") if isinstance(m.get("thumbnail"), dict) else None
    caption = m.get("description") or m.get("title") or None
    return MediaRef(
        uri=uri,
        ts=media_ts(m) or fallback_ts,
        caption=caption,
        thumb_uri=thumb if is_local_uri(thumb) else None,
    )


def walk_media(o: Any, fallback_ts: float | None = None) -> Iterator[MediaRef]:
    """Every dict with a local image/video ``uri`` anywhere inside ``o``."""
    if isinstance(o, dict):
        ref = media_ref(o, fallback_ts)
        if ref:
            yield ref
            return
        for k, v in o.items():
            if k == "thumbnail":
                continue
            yield from walk_media(v, fallback_ts)
    elif isinstance(o, list):
        for x in o:
            yield from walk_media(x, fallback_ts)


def top_list(data: Any) -> list[Any]:
    """FB wraps lists as either a bare list or {"something_v2": [...]}."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                return v
    return []
