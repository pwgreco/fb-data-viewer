"""Records the parsers produce. Parsers are pure: JSON in, these out. URIs are unresolved
export-relative strings; the parse phase maps them to files."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MediaRef:
    uri: str
    ts: float | None = None
    caption: str | None = None
    thumb_uri: str | None = None


@dataclass
class Attachment:
    """A non-gallery file in a message (sticker, audio, file) or a gallery item (photo...)."""

    type: str  # photo | video | gif | audio | file | sticker
    uri: str
    ts: float | None = None
    name: str | None = None
    thumb_uri: str | None = None

    @property
    def is_gallery(self) -> bool:
        return self.type in ("photo", "video", "gif")


@dataclass
class Message:
    ts: float
    sender: str | None
    content: str | None
    attachments: list[Attachment] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)  # reactions, share, call, unsent


@dataclass
class Thread:
    key: str  # folder/dirname, e.g. inbox/alicesmith_10001
    folder: str
    title: str | None
    participants: list[str]
    messages: list[Message] = field(default_factory=list)


@dataclass
class Post:
    kind: str  # post | comment | story | video
    source: str  # gallery source for its media: posts | stories | videos | other
    ts: float | None
    title: str | None
    text: str | None
    media: list[MediaRef] = field(default_factory=list)


@dataclass
class Album:
    name: str | None
    description: str | None
    source: str  # albums | profile
    media: list[MediaRef] = field(default_factory=list)


@dataclass
class ParseResult:
    threads: list[Thread] = field(default_factory=list)
    posts: list[Post] = field(default_factory=list)
    albums: list[Album] = field(default_factory=list)
