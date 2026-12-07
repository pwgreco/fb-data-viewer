"""your_videos.json ({"videos_v2": [...]}) and your_uncategorized_photos.json
({"other_photos_v2": [...]}): flat media lists, each item a little post."""

from __future__ import annotations

from typing import Any

from ..model import ParseResult, Post
from .common import media_ref, top_list


def parse(path: str, data: Any) -> ParseResult:
    out = ParseResult()
    source = "videos" if path.endswith("your_videos.json") else "other"
    for item in top_list(data):
        if not isinstance(item, dict):
            continue
        ref = media_ref(item)
        if ref is None:
            continue
        out.posts.append(
            Post(
                kind="video" if source == "videos" else "post",
                source=source,
                ts=ref.ts,
                title=item.get("title"),
                text=item.get("description"),
                media=[ref],
            )
        )
    return out
