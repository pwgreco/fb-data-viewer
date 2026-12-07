"""Union virtual filesystem over the zips and extracted folders in a data directory.

Every entry gets an *export-relative* path (e.g. ``your_facebook_activity/messages/...``),
whichever container it lives in. Only zip central directories are read when listing.
"""

from __future__ import annotations

import os
import posixpath
import struct
import threading
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .config import SIDECAR

# Top-level folder names found in Facebook exports, old and new layouts. A path is cut so
# it starts at the first of these, which removes any wrapper folder a zip or copy added.
KNOWN_TOP = {
    "your_facebook_activity",
    "personal_information",
    "connections",
    "logged_information",
    "security_and_login_information",
    "apps_and_websites_off_of_facebook",
    "preferences",
    "ads_information",
    "activity_messages",
    "this_profile's_activity_across_facebook",
    "messages",
    "posts",
    "photos_and_videos",
    "comments",
    "comments_and_reactions",
    "stories",
    "friends",
    "friends_and_followers",
    "profile_information",
    "groups",
    "events",
    "pages",
    "saved_items_and_collections",
    "search",
    "location",
    "about_you",
    "files",
}

DEDUPE_MAP = "fbviewer_dedupe_map.json"


def normalize(path: str) -> str:
    p = path.replace("\\", "/").lstrip("/")
    parts = [x for x in p.split("/") if x and x != "."]
    for i, part in enumerate(parts):
        if part in KNOWN_TOP:
            return "/".join(parts[i:])
    return "/".join(parts)


@dataclass(frozen=True)
class ContainerInfo:
    rel: str  # path relative to the data dir ("." for loose files at its top)
    kind: str  # "zip" | "dir"
    size: int
    mtime: float

    @property
    def fingerprint(self) -> str:
        return f"{self.kind}:{self.size}:{int(self.mtime)}"


@dataclass(frozen=True)
class Entry:
    path: str  # export-relative
    member: str  # zip member name, or path relative to the dir container
    size: int
    mtime: float
    crc: int | None
    compress: int | None  # zipfile compress type, None for dir files


def discover(root: Path) -> list[ContainerInfo]:
    """Zips anywhere under root become zip containers; loose files are grouped by their
    top-level folder (or "." for files directly in root) into dir containers."""
    zips: list[ContainerInfo] = []
    dirs: dict[str, list[int | float]] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        if d == root:
            dirnames[:] = [n for n in dirnames if n != SIDECAR and not n.startswith(".")]
        dirnames.sort()
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            full = d / name
            try:
                st = full.stat()
            except OSError:
                continue
            rel = full.relative_to(root).as_posix()
            if name.lower().endswith(".zip"):
                zips.append(ContainerInfo(rel, "zip", st.st_size, st.st_mtime))
                continue
            top = rel.split("/", 1)[0] if "/" in rel else "."
            agg = dirs.setdefault(top, [0, 0.0, 0])
            agg[0] += st.st_size
            agg[1] = max(agg[1], st.st_mtime)
            agg[2] += 1
    out = zips + [
        # count folded into size so adding an empty-ish file still changes the fingerprint
        ContainerInfo(top, "dir", int(a[0]) + int(a[2]), float(a[1]))
        for top, a in sorted(dirs.items())
    ]
    return out


def iter_entries(root: Path, c: ContainerInfo) -> Iterator[Entry]:
    if c.kind == "zip":
        with zipfile.ZipFile(root / c.rel) as zf:
            for zi in zf.infolist():
                if zi.is_dir():
                    continue
                try:
                    mtime = _zip_time(zi.date_time)
                except (ValueError, OverflowError):
                    mtime = 0.0
                yield Entry(
                    normalize(zi.filename),
                    zi.filename,
                    zi.file_size,
                    mtime,
                    zi.CRC,
                    zi.compress_type,
                )
        return
    base = root if c.rel == "." else root / c.rel
    if c.rel == ".":
        files = sorted(p for p in root.iterdir() if p.is_file() and not p.name.startswith("."))
    else:
        files = sorted(p for p in base.rglob("*") if p.is_file() and not p.name.startswith("."))
    for p in files:
        if p.name.lower().endswith(".zip"):
            continue
        st = p.stat()
        member = p.relative_to(base).as_posix()
        yield Entry(normalize(member), member, st.st_size, st.st_mtime, None, None)


def _zip_time(dt: tuple[int, int, int, int, int, int]) -> float:
    import calendar

    return float(calendar.timegm((*dt, 0, 0, 0)))


class Reader:
    """Opens entries for reading. Keeps one ZipFile per container (zipfile's shared file
    handle is lock-protected, so concurrent reads from threads are safe)."""

    def __init__(self, root: Path):
        self.root = root
        self._zips: dict[str, zipfile.ZipFile] = {}
        self._lock = threading.Lock()

    def _zip(self, container: str) -> zipfile.ZipFile:
        with self._lock:
            zf = self._zips.get(container)
            if zf is None:
                zf = zipfile.ZipFile(self.root / container)
                self._zips[container] = zf
            return zf

    def dir_path(self, container: str, member: str) -> Path:
        base = self.root if container == "." else self.root / container
        return base / member

    def open(self, kind: str, container: str, member: str) -> BinaryIO:
        if kind == "zip":
            return self._zip(container).open(member)  # type: ignore[return-value]
        return open(self.dir_path(container, member), "rb")

    def read(self, kind: str, container: str, member: str) -> bytes:
        with self.open(kind, container, member) as f:
            return f.read()

    def raw_span(self, kind: str, container: str, member: str) -> tuple[Path, int] | None:
        """(file, byte offset) where the entry's bytes sit uncompressed on disk, so they can
        be served with Range requests directly. None for compressed zip entries."""
        if kind == "dir":
            return self.dir_path(container, member), 0
        zf = self._zip(container)
        zi = zf.getinfo(member)
        if zi.compress_type != zipfile.ZIP_STORED or zi.flag_bits & 0x1:
            return None
        path = self.root / container
        with open(path, "rb") as f:
            f.seek(zi.header_offset)
            header = f.read(30)
        sig, *_rest = struct.unpack("<4s26s", header)
        if sig != b"PK\x03\x04":
            return None
        name_len, extra_len = struct.unpack("<HH", header[26:30])
        return path, zi.header_offset + 30 + name_len + extra_len

    def close(self) -> None:
        with self._lock:
            for zf in self._zips.values():
                zf.close()
            self._zips.clear()


def basename(path: str) -> str:
    return posixpath.basename(path)
