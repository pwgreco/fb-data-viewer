"""Photo albums: posts/album/N.json (new) or photos_and_videos/album/N.json (old).
Albums named like profile/cover pictures become the "profile" gallery source."""

from __future__ import annotations

from typing import Any

from ..model import Album, ParseResult
from .common import media_ref

PROFILE_NAMES = {"profile pictures", "cover photos", "profile photos", "cover pictures"}


def parse(path: str, data: Any) -> ParseResult:
    if not isinstance(data, dict):
        return ParseResult()
    name = data.get("name")
    source = "profile" if isinstance(name, str) and name.lower() in PROFILE_NAMES else "albums"
    album = Album(name=name, description=data.get("description"), source=source)
    for p in data.get("photos") or []:
        if isinstance(p, dict):
            ref = media_ref(p)
            if ref:
                album.media.append(ref)
    return ParseResult(albums=[album])
