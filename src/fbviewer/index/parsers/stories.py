"""Stories: stories/*.json. Shapes vary between export versions, so media is found by
walking each story item for anything with a local image/video uri."""

from __future__ import annotations

from typing import Any

from ...text import to_seconds
from ..model import ParseResult, Post
from .common import top_list, walk_media
from .posts import post_text


def parse(path: str, data: Any) -> ParseResult:
    out = ParseResult()
    for item in top_list(data):
        if not isinstance(item, dict):
            continue
        ts = to_seconds(item.get("timestamp"))
        media = list(walk_media(item, ts))
        if not media and not post_text(item):
            continue
        out.posts.append(
            Post(
                kind="story",
                source="stories",
                ts=ts,
                title=item.get("title"),
                text=post_text(item),
                media=media,
            )
        )
    return out
