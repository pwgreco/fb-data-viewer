"""Your posts: posts/your_posts*.json (a list, or {"status_updates_v2": [...]})."""

from __future__ import annotations

from typing import Any

from ...text import to_seconds
from ..model import ParseResult, Post
from .common import top_list, walk_media


def post_text(item: dict[str, Any]) -> str | None:
    texts = [d["post"] for d in item.get("data") or [] if isinstance(d, dict) and d.get("post")]
    return "\n\n".join(texts) or None


def parse(path: str, data: Any) -> ParseResult:
    out = ParseResult()
    for item in top_list(data):
        if not isinstance(item, dict):
            continue
        ts = to_seconds(item.get("timestamp"))
        out.posts.append(
            Post(
                kind="post",
                source="posts",
                ts=ts,
                title=item.get("title"),
                text=post_text(item),
                media=list(walk_media(item.get("attachments"), ts)),
            )
        )
    return out
