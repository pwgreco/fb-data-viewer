"""Progress shared between an indexing/combine job thread and the API (read-only there)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Progress:
    running: bool = False
    phase: str = "idle"
    done: int = 0
    total: int = 0
    detail: str = ""
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None
    result: dict[str, Any] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def start(self) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running, self.error, self.result = True, None, {}
            self.started_at, self.finished_at = time.time(), None
            return True

    def phase_(self, phase: str, total: int = 0, detail: str = "") -> None:
        self.phase, self.total, self.done, self.detail = phase, total, 0, detail

    def step(self, n: int = 1) -> None:
        self.done += n

    def finish(self, error: str | None = None, **result: Any) -> None:
        self.error = error
        self.result = result
        self.phase = "error" if error else "done"
        self.finished_at = time.time()
        self.running = False

    def snapshot(self) -> dict[str, Any]:
        return {k: v for k, v in vars(self).items() if not k.startswith("_")}
