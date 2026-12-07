"""Messenger threads: messages/<folder>/<thread>/message_N.json.

Handles the classic export (sender_name, timestamp_ms, photos/videos/...) and the newer
E2EE-style export (senderName, timestamp, text, media)."""

from __future__ import annotations

from typing import Any

from ...text import kind_of, to_seconds
from ..model import Attachment, Message, ParseResult, Thread
from .common import is_local_uri

LISTS = {
    "photos": "photo",
    "videos": "video",
    "gifs": "gif",
    "audio_files": "audio",
    "files": "file",
}


def _thread_key(path: str) -> tuple[str, str]:
    parts = path.split("/")
    i = len(parts) - 1 - parts[::-1].index("messages")
    folder, name = parts[i + 1], parts[i + 2]
    return f"{folder}/{name}", folder


def _attachments(m: dict[str, Any]) -> list[Attachment]:
    out: list[Attachment] = []
    for key, typ in LISTS.items():
        for a in m.get(key) or []:
            if isinstance(a, dict) and is_local_uri(a.get("uri")):
                thumb = (a.get("thumbnail") or {}).get("uri")
                out.append(
                    Attachment(
                        typ,
                        a["uri"],
                        to_seconds(a.get("creation_timestamp")),
                        thumb_uri=thumb if is_local_uri(thumb) else None,
                    )
                )
    for a in m.get("media") or []:  # E2EE format: one list, type from extension
        if isinstance(a, dict) and is_local_uri(a.get("uri")):
            k = kind_of(a["uri"])
            typ = {"image": "photo", "video": "video", "audio": "audio"}.get(k, "file")
            out.append(Attachment(typ, a["uri"], to_seconds(a.get("creation_timestamp"))))
    sticker = m.get("sticker")
    if isinstance(sticker, dict) and is_local_uri(sticker.get("uri")):
        out.append(Attachment("sticker", sticker["uri"]))
    return out


def _extra(m: dict[str, Any]) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    reactions = [
        {"reaction": r.get("reaction"), "actor": r.get("actor")}
        for r in m.get("reactions") or []
        if isinstance(r, dict)
    ]
    if reactions:
        extra["reactions"] = reactions
    share = m.get("share")
    if isinstance(share, dict) and (share.get("link") or share.get("share_text")):
        extra["share"] = {"link": share.get("link"), "text": share.get("share_text")}
    if m.get("call_duration") is not None:
        extra["call_duration"] = m["call_duration"]
    if m.get("is_unsent"):
        extra["unsent"] = True
    return extra


def parse(path: str, data: Any) -> ParseResult:
    if not isinstance(data, dict):
        return ParseResult()
    key, folder = _thread_key(path)
    participants = [
        p.get("name") if isinstance(p, dict) else p
        for p in data.get("participants") or []
        if (isinstance(p, dict) and p.get("name")) or isinstance(p, str)
    ]
    thread = Thread(
        key=key,
        folder=folder,
        title=data.get("title") or data.get("threadName"),
        participants=[p for p in participants if isinstance(p, str)],
    )
    for m in data.get("messages") or []:
        if not isinstance(m, dict):
            continue
        ts = to_seconds(m.get("timestamp_ms")) or to_seconds(m.get("timestamp"))
        if ts is None:
            continue
        thread.messages.append(
            Message(
                ts=ts,
                sender=m.get("sender_name") or m.get("senderName"),
                content=m.get("content") if "content" in m else m.get("text"),
                attachments=_attachments(m),
                extra=_extra(m),
            )
        )
    return ParseResult(threads=[thread])
