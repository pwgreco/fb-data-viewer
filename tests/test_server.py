"""Run the real server (uvicorn, real threadpool) once: catches threading issues that the
in-process TestClient can hide."""

import json
import socket
import threading
import time
import urllib.request

import uvicorn

from fbviewer.api.app import create_app
from fbviewer.config import Library
from fbviewer.fixture import EXPECTED


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_real_server_serves_concurrent_requests(indexed: Library):
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(indexed, start_index=False), host="127.0.0.1", port=port, log_level="error"
        )
    )
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        base = f"http://127.0.0.1:{port}"
        paths = [
            "/api/gallery/timeline",
            "/api/gallery/sources",
            "/api/gallery",
            "/api/threads",
            "/api/status",
            "/api/search?q=cafe",
        ] * 5
        results: list[int] = []

        def fetch(p: str) -> None:
            with urllib.request.urlopen(base + p) as r:
                json.load(r)
                results.append(r.status)

        threads = [threading.Thread(target=fetch, args=(p,)) for p in paths]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        assert results == [200] * len(paths)
        with urllib.request.urlopen(base + "/api/gallery") as r:
            assert json.load(r)["total"] == EXPECTED["media"]
    finally:
        server.should_exit = True
        t.join(timeout=5)
