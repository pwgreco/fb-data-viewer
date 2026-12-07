"""Phase 3: parse every recognised JSON file and rebuild the derived tables
(threads, messages, posts, albums, media, media_refs, search_fts) in one transaction.

Readers keep seeing the previous index until the commit."""

from __future__ import annotations

import hashlib
import json
import logging
import posixpath
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..db import DERIVED_TABLES, get_meta, set_meta
from ..text import load_fb_json
from ..vfs import DEDUPE_MAP, Reader
from .model import Album, MediaRef, ParseResult, Post, Thread
from .parsers import messages as messages_parser
from .progress import Progress
from .registry import parser_for

log = logging.getLogger("fbviewer")

PARSER_VERSION = "1"

# When one photo is referenced from several places, the gallery's "source" filter and the
# caption come from the highest-priority reference.
SOURCE_PRIORITY = {
    "posts": 0,
    "albums": 1,
    "profile": 2,
    "stories": 3,
    "videos": 4,
    "messages": 5,
    "other": 9,
}


@dataclass(frozen=True)
class FileRow:
    id: int
    path: str
    member: str
    kind: str
    canonical_id: int
    sha256: str | None
    ckind: str
    rel: str
    cmtime: float


@dataclass
class Ref:
    canon: int
    source: str
    context_type: str
    context_id: int | None
    caption: str | None
    ts: float | None
    thumb: int | None = None


def thumb_key(f: FileRow) -> str:
    if f.sha256:
        return f.sha256
    return hashlib.sha256(f"{f.rel}\0{f.member}".encode()).hexdigest()


class Resolver:
    """Maps a URI from the JSON to a file. Exact export path first, then the dedupe map a
    combined archive carries, then the file with the same name sharing the longest
    trailing run of folders (exports sometimes move media between folders)."""

    def __init__(self, winners: dict[str, FileRow], dedupe_map: dict[str, str]):
        self.winners = winners
        self.dedupe_map = dedupe_map
        self.by_name: dict[str, list[FileRow]] = defaultdict(list)
        for f in winners.values():
            self.by_name[posixpath.basename(f.path)].append(f)
        self.misses = 0

    def resolve(self, uri: str) -> FileRow | None:
        from ..vfs import normalize

        norm = normalize(uri)
        f = self.winners.get(norm)
        if f:
            return f
        mapped = self.dedupe_map.get(norm)
        if mapped and mapped in self.winners:
            return self.winners[mapped]
        cands = self.by_name.get(posixpath.basename(norm))
        if not cands:
            self.misses += 1
            return None
        want = norm.split("/")[::-1]

        def score(c: FileRow) -> int:
            n = 0
            for a, b in zip(want, c.path.split("/")[::-1], strict=False):
                if a != b:
                    break
                n += 1
            return n

        return max(cands, key=score)


def load_files(conn: sqlite3.Connection) -> tuple[dict[int, FileRow], dict[str, FileRow]]:
    rows = conn.execute(
        "SELECT f.id, f.path, f.member, f.kind, f.canonical_id, f.sha256,"
        " c.kind AS ckind, c.rel, c.mtime AS cmtime"
        " FROM files f JOIN containers c ON c.id = f.container_id ORDER BY f.id"
    ).fetchall()
    by_id: dict[int, FileRow] = {}
    winners: dict[str, FileRow] = {}
    for r in rows:
        f = FileRow(
            r["id"],
            r["path"],
            r["member"],
            r["kind"],
            r["canonical_id"] or r["id"],
            r["sha256"],
            r["ckind"],
            r["rel"],
            r["cmtime"],
        )
        by_id[f.id] = f
        # Same path in several containers: the most recently modified container wins
        # (a newer export supersedes an older one).
        cur = winners.get(f.path)
        if cur is None or f.cmtime > cur.cmtime:
            winners[f.path] = f
    return by_id, winners


def needs_build(conn: sqlite3.Connection, files_sig: str) -> bool:
    return (
        get_meta(conn, "parser_version") != PARSER_VERSION
        or get_meta(conn, "built_sig") != files_sig
    )


def files_signature(conn: sqlite3.Connection, dedupe_sig: str) -> str:
    h = hashlib.sha1(dedupe_sig.encode())
    for r in conn.execute("SELECT rel, fingerprint FROM containers ORDER BY rel"):
        h.update(f"{r[0]}={r[1]};".encode())
    return h.hexdigest()


class Builder:
    def __init__(self, conn: sqlite3.Connection, reader: Reader, thumbs_dir: Path):
        self.conn = conn
        self.reader = reader
        self.thumbs_dir = thumbs_dir
        self.refs: list[Ref] = []
        self.non_gallery: set[int] = set()  # stickers, FB thumbnails
        self.next_id = {"thread": 1, "message": 1, "post": 1, "album": 1}
        self.fts: list[tuple[str, str | None, str, int, float | None]] = []
        self.sender_threads: Counter[str] = Counter()

    def _id(self, kind: str) -> int:
        i = self.next_id[kind]
        self.next_id[kind] = i + 1
        return i

    def _canon(self, uri: str | None) -> int | None:
        if not uri:
            return None
        f = self.resolver.resolve(uri)
        return f.canonical_id if f else None

    def _media_refs(self, refs: Iterable[MediaRef], source: str, ctype: str, cid: int) -> None:
        for m in refs:
            canon = self._canon(m.uri)
            if canon is None:
                continue
            thumb = self._canon(m.thumb_uri)
            if thumb is not None:
                self.non_gallery.add(thumb)
            self.refs.append(Ref(canon, source, ctype, cid, m.caption, m.ts, thumb))

    def _read_json(self, f: FileRow) -> Any:
        return load_fb_json(self.reader.read(f.ckind, f.rel, f.member))

    def build(self, progress: Progress) -> dict[str, int]:
        self.by_id, winners = load_files(self.conn)
        dedupe_map: dict[str, str] = {}
        if DEDUPE_MAP in winners:
            try:
                dedupe_map = json.loads(
                    self.reader.read(
                        winners[DEDUPE_MAP].ckind,
                        winners[DEDUPE_MAP].rel,
                        winners[DEDUPE_MAP].member,
                    )
                )
            except (ValueError, OSError) as e:
                log.warning("unreadable %s: %s", DEDUPE_MAP, e)
        self.resolver = Resolver(winners, dedupe_map)

        jobs = [(f, parser_for(f.path)) for f in winners.values() if f.kind == "json"]
        jobs = [(f, p) for f, p in jobs if p is not None]
        thread_files: dict[str, list[FileRow]] = defaultdict(list)
        other_jobs = []
        for f, p in jobs:
            if p is messages_parser.parse:
                key, _ = messages_parser._thread_key(f.path)
                thread_files[key].append(f)
            else:
                other_jobs.append((f, p))

        progress.phase_("parse", len(jobs))
        c = self.conn
        c.execute("BEGIN")
        for t in DERIVED_TABLES:
            c.execute(f"DELETE FROM {t}")

        posts: list[Post] = []
        albums: list[Album] = []
        for f, parse in other_jobs:
            progress.detail = f.path
            res = self._parse(f, parse)
            posts += res.posts
            albums += res.albums
            progress.step()
        self._insert_albums(albums)
        self._insert_posts(posts)

        for files in thread_files.values():
            merged: Thread | None = None
            for f in sorted(files, key=lambda x: x.path):
                progress.detail = f.path
                res = self._parse(f, messages_parser.parse)
                progress.step()
                for t in res.threads:
                    if merged is None:
                        merged = t
                    else:
                        merged.messages += t.messages
                        merged.title = merged.title or t.title
                        merged.participants += [
                            p for p in t.participants if p not in merged.participants
                        ]
            if merged:
                self._insert_thread(merged)
            if len(self.fts) > 5000:
                self._flush_fts()
        self._flush_fts()

        n_media = self._insert_media()
        owner = self.sender_threads.most_common(1)
        if owner:
            set_meta(c, "owner_name", owner[0][0])
        set_meta(c, "parser_version", PARSER_VERSION)
        c.commit()
        if self.resolver.misses:
            log.info("%d media URIs did not match any file", self.resolver.misses)
        return {
            "media": n_media,
            "threads": self.next_id["thread"] - 1,
            "messages": self.next_id["message"] - 1,
            "posts": self.next_id["post"] - 1,
            "unresolved_uris": self.resolver.misses,
        }

    def _parse(self, f: FileRow, parse: Any) -> ParseResult:
        try:
            return parse(f.path, self._read_json(f))
        except Exception as e:  # one bad file must not stop the index
            log.warning("parse failed for %s: %s: %s", f.path, type(e).__name__, e)
            return ParseResult()

    def _insert_albums(self, albums: list[Album]) -> None:
        rows = []
        for a in albums:
            aid = self._id("album")
            rows.append((aid, a.name, a.description, a.source))
            self._media_refs(a.media, a.source, "album", aid)
        self.conn.executemany("INSERT INTO albums VALUES (?,?,?,?)", rows)

    def _insert_posts(self, posts: list[Post]) -> None:
        rows = []
        for p in posts:
            pid = self._id("post")
            rows.append((pid, p.kind, p.ts, p.title, p.text))
            self._media_refs(p.media, p.source, "post", pid)
            body = " ".join(x for x in (p.text, p.title if p.kind != "post" else None) if x)
            if body:
                self.fts.append((body, None, p.kind, pid, p.ts))
        self.conn.executemany("INSERT INTO posts VALUES (?,?,?,?,?)", rows)

    def _insert_thread(self, t: Thread) -> None:
        tid = self._id("thread")
        t.messages.sort(key=lambda m: m.ts)
        rows = []
        senders: set[str] = set()
        for m in t.messages:
            mid = self._id("message")
            atts = []
            for a in m.attachments:
                canon = self._canon(a.uri)
                if canon is None:
                    atts.append({"type": a.type, "missing": True})
                    continue
                entry: dict[str, Any] = {"type": a.type, "file": canon}
                if a.is_gallery:
                    thumb = self._canon(a.thumb_uri)
                    if thumb is not None:
                        self.non_gallery.add(thumb)
                    self.refs.append(Ref(canon, "messages", "message", mid, None, m.ts, thumb))
                else:
                    self.non_gallery.add(canon)
                atts.append(entry)
            extra = dict(m.extra)
            if atts:
                extra["attachments"] = atts
            rows.append((mid, tid, m.ts, m.sender, m.content, json.dumps(extra) if extra else None))
            if m.sender:
                senders.add(m.sender)
            if m.content:
                self.fts.append((m.content, m.sender, "message", mid, m.ts))
        for s in senders:
            self.sender_threads[s] += 1
        first = t.messages[0].ts if t.messages else None
        last = t.messages[-1].ts if t.messages else None
        self.conn.execute(
            "INSERT INTO threads VALUES (?,?,?,?,?,?,?,?)",
            (
                tid,
                t.key,
                t.folder,
                t.title,
                json.dumps(t.participants),
                len(t.messages),
                first,
                last,
            ),
        )
        self.conn.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?)", rows)

    def _flush_fts(self) -> None:
        self.conn.executemany(
            "INSERT INTO search_fts(body, person, kind, ref_id, ts) VALUES (?,?,?,?,?)",
            self.fts,
        )
        self.fts.clear()

    def _insert_media(self) -> int:
        winners_canon = {
            f.canonical_id for f in self.resolver.winners.values() if f.kind in ("image", "video")
        }
        refs_by: dict[int, list[Ref]] = defaultdict(list)
        for r in self.refs:
            refs_by[r.canon].append(r)
        gallery = (winners_canon - self.non_gallery) | set(refs_by)
        dup_counts = Counter(f.canonical_id for f in self.by_id.values())

        media_rows = []
        ref_rows = []
        media_id: dict[int, int] = {}
        # Stable order: by canonical file id.
        for i, canon in enumerate(sorted(gallery), start=1):
            f = self.by_id.get(canon)
            if f is None or f.kind not in ("image", "video"):
                continue
            refs = sorted(refs_by.get(canon, []), key=lambda r: SOURCE_PRIORITY.get(r.source, 9))
            source = refs[0].source if refs else "other"
            ts = next((r.ts for r in refs if r.ts), None)
            caption = next((r.caption for r in refs if r.caption), None)
            thumb = next((r.thumb for r in refs if r.thumb), None)
            key = thumb_key(f)
            has_thumb = (self.thumbs_dir / key[:2] / f"{key}.webp").exists()
            media_rows.append(
                (
                    i,
                    canon,
                    f.kind,
                    source,
                    ts,
                    ts or 0.0,
                    caption,
                    dup_counts[canon],
                    thumb,
                    key,
                    None,
                    None,
                    1 if has_thumb else 0,
                )
            )
            media_id[canon] = i
            ref_rows += [(i, r.source, r.context_type, r.context_id, r.caption, r.ts) for r in refs]
        self.conn.executemany(
            "INSERT INTO media(id, file_id, kind, source, ts, sort_ts, caption, dup_count,"
            " thumb_file_id, thumb_key, width, height, thumb_status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            media_rows,
        )
        self.conn.executemany("INSERT INTO media_refs VALUES (?,?,?,?,?,?)", ref_rows)
        return len(media_rows)


def build(
    conn: sqlite3.Connection, reader: Reader, thumbs_dir: Path, progress: Progress, sig: str
) -> dict[str, int]:
    stats = Builder(conn, reader, thumbs_dir).build(progress)
    set_meta(conn, "built_sig", sig)
    conn.commit()
    return stats
