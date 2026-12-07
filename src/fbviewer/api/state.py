"""Per-app state: the library, background jobs, shared reader and video cache."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from fastapi import Request

from .. import db
from ..config import Library
from ..index.progress import Progress
from ..vfs import Reader
from ..video_cache import VideoCache


@dataclass
class AppState:
    lib: Library
    reader: Reader
    cache: VideoCache
    index: Progress = field(default_factory=Progress)
    combine: Progress = field(default_factory=Progress)
    stop: threading.Event = field(default_factory=threading.Event)

    def run_job(self, progress: Progress, fn: Callable[[], Any]) -> bool:
        if not progress.start():
            return False

        def target() -> None:
            try:
                fn()
            except Exception as e:  # recorded in progress; the server keeps running
                if progress.running:
                    progress.finish(error=f"{type(e).__name__}: {e}")

        threading.Thread(target=target, daemon=True, name=f"job-{id(progress)}").start()
        return True


def get_state(request: Request) -> AppState:
    return request.app.state.fbv


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    st: AppState = request.app.state.fbv
    conn = db.init(st.lib.db_path)
    try:
        yield conn
    finally:
        conn.close()
