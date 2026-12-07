"""Your comments: comments_and_reactions/comments.json (new) or comments/comments.json (old)."""

from __future__ import annotations

from typing import Any

from ...text import to_seconds
from ..model import ParseResult, Post
from .common import top_list, walk_media


def parse(path: str, data: Any) -> ParseResult:
    out = ParseResult()
    for item in top_list(data):
        if not isinstance(item, dict):
            continue
        texts = []
        ts = to_seconds(item.get("timestamp"))
        for d in item.get("data") or []:
            c = d.get("comment") if isinstance(d, dict) else None
            if isinstance(c, dict) and c.get("comment"):
                texts.append(c["comment"])
                ts = ts or to_seconds(c.get("timestamp"))
        if not texts:
            continue
        out.posts.append(
            Post(
                kind="comment",
                source="posts",
                ts=ts,
                title=item.get("title"),
                text="\n".join(texts),
                media=list(walk_media(item.get("attachments"), ts)),
            )
        )
    return out
