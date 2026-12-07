"""Size-capped LRU cache of videos/audio extracted from compressed zip entries, so they
can be served with HTTP Range (seeking). Stored (uncompressed) entries never need it."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from .vfs import Reader


class VideoCache:
    def __init__(self, directory: Path, cap_bytes: int):
        self.dir = directory
        self.cap = cap_bytes
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def get(self, key: str, ext: str, reader: Reader, ckind: str, rel: str, member: str) -> Path:
        path = self.dir / f"{key}{ext}"
        with self._lock(key):
            if path.exists():
                os.utime(path)  # mtime = last use
                return path
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".partial")
            with reader.open(ckind, rel, member) as fin, open(tmp, "wb") as fout:
                while chunk := fin.read(1 << 20):
                    fout.write(chunk)
            os.replace(tmp, path)
        self.evict(keep=path)
        return path

    def evict(self, keep: Path | None = None) -> None:
        files = [p for p in self.dir.iterdir() if p.is_file() and not p.name.endswith(".partial")]
        files.sort(key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        for p in files:
            if total <= self.cap:
                break
            if p == keep:
                continue
            total -= p.stat().st_size
            p.unlink(missing_ok=True)

    def usage(self) -> int:
        if not self.dir.exists():
            return 0
        return sum(p.stat().st_size for p in self.dir.iterdir() if p.is_file())

    def clear(self) -> int:
        n = 0
        if self.dir.exists():
            for p in self.dir.iterdir():
                if p.is_file():
                    p.unlink()
                    n += 1
        return n
