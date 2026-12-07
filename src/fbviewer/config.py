"""A Library = one data directory plus its .fbviewer/ sidecar (index, thumbs, video cache)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SIDECAR = ".fbviewer"
DEFAULT_VIDEO_CACHE_GB = 10.0


@dataclass(frozen=True)
class Library:
    root: Path
    video_cache_bytes: int = int(DEFAULT_VIDEO_CACHE_GB * 1024**3)

    @classmethod
    def open(cls, root: str | Path, video_cache_gb: float | None = None) -> Library:
        r = Path(root).expanduser().resolve()
        if not r.is_dir():
            raise SystemExit(f"not a directory: {r}")
        if video_cache_gb is None:
            video_cache_gb = float(os.environ.get("FBV_VIDEO_CACHE_GB", DEFAULT_VIDEO_CACHE_GB))
        lib = cls(r, int(video_cache_gb * 1024**3))
        try:
            for d in (lib.sidecar, lib.thumbs_dir, lib.video_cache_dir, lib.tmp_dir):
                d.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise SystemExit(f"cannot write the index folder {lib.sidecar}: {e}") from e
        return lib

    @property
    def sidecar(self) -> Path:
        return self.root / SIDECAR

    @property
    def db_path(self) -> Path:
        return self.sidecar / "index.db"

    @property
    def thumbs_dir(self) -> Path:
        return self.sidecar / "thumbs"

    @property
    def video_cache_dir(self) -> Path:
        return self.sidecar / "video-cache"

    @property
    def tmp_dir(self) -> Path:
        return self.sidecar / "tmp"

    @property
    def log_path(self) -> Path:
        return self.sidecar / "index.log"
