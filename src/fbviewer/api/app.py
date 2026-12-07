"""FastAPI app factory. Serves the API and the built Svelte frontend from one process."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib import resources
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from ..config import Library
from ..index.runner import run_index, setup_logging
from ..vfs import Reader
from ..video_cache import VideoCache
from . import gallery, media, messages, search, status
from .state import AppState

NOT_BUILT = """<!doctype html><title>fb-data-viewer</title>
<p>The frontend is not built. Run <code>scripts/setup.sh</code> (or
<code>cd frontend && npm run build</code>).
The API is up at <a href="/api/status">/api/status</a>.</p>"""


def create_app(lib: Library, *, start_index: bool = True) -> FastAPI:
    st = AppState(
        lib=lib,
        reader=Reader(lib.root),
        cache=VideoCache(lib.video_cache_dir, lib.video_cache_bytes),
    )
    setup_logging(lib)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if start_index:
            st.run_job(st.index, lambda: run_index(lib, st.index, stop=st.stop))
        yield
        st.stop.set()
        st.reader.close()

    app = FastAPI(title="fb-data-viewer", lifespan=lifespan)
    app.state.fbv = st
    for r in (gallery.router, messages.router, search.router, status.router, media.router):
        app.include_router(r)

    static = Path(str(resources.files("fbviewer").joinpath("static")))
    if (static / "index.html").exists():
        app.mount("/", StaticFiles(directory=static, html=True), name="static")
    else:

        @app.get("/", response_class=HTMLResponse)
        def not_built() -> str:
            return NOT_BUILT

    return app


def create_app_from_env() -> FastAPI:
    """For `uvicorn --factory` in scripts/dev.sh: data dir from FBV_DATA_DIR."""
    return create_app(Library.open(os.environ["FBV_DATA_DIR"]))
