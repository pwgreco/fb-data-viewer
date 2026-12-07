"""Maps export-relative JSON paths to parsers. First matching pattern wins.

To support a new FB data category, add a parser module and a line here (see the
/add-parser skill)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .model import ParseResult
from .parsers import albums, comments, messages, posts, stories, videos

Parser = Callable[[str, Any], ParseResult]

PARSERS: list[tuple[re.Pattern[str], Parser]] = [
    (re.compile(r"(^|/)messages/[^/]+/[^/]+/message_\d+\.json$"), messages.parse),
    (re.compile(r"(^|/)(posts|photos_and_videos)/album/\d+\.json$"), albums.parse),
    (re.compile(r"(^|/)(posts|photos_and_videos)/your_videos\.json$"), videos.parse),
    (re.compile(r"(^|/)(posts|photos_and_videos)/your_uncategorized_photos\.json$"), videos.parse),
    (re.compile(r"(^|/)posts/your_posts[^/]*\.json$"), posts.parse),
    (re.compile(r"(^|/)comments(_and_reactions)?/comments[^/]*\.json$"), comments.parse),
    (re.compile(r"(^|/)stories/[^/]+\.json$"), stories.parse),
]


def parser_for(path: str) -> Parser | None:
    for pattern, fn in PARSERS:
        if pattern.search(path):
            return fn
    return None
