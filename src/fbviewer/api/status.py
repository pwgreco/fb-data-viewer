"""Index status, re-index, duplicate summary and the combine job."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..combine import combine
from ..index import dedupe
from ..index.runner import run_index
from .state import AppState, get_conn, get_state

router = APIRouter(prefix="/api")


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    out = {}
    for table in ("containers", "files", "media", "threads", "messages", "posts"):
        out[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    out["thumbs_pending"] = conn.execute(
        "SELECT COUNT(*) FROM media WHERE thumb_status=0"
    ).fetchone()[0]
    return out


@router.get("/status")
def status(
    conn: sqlite3.Connection = Depends(get_conn), st: AppState = Depends(get_state)
) -> dict[str, Any]:
    return {
        "data_dir": str(st.lib.root),
        "index": st.index.snapshot(),
        "combine": st.combine.snapshot(),
        "counts": counts(conn),
        "dupes": dedupe.summary(conn),
        "video_cache": {"bytes": st.cache.usage(), "cap": st.cache.cap},
    }


@router.post("/index")
def reindex(st: AppState = Depends(get_state)) -> dict[str, bool]:
    started = st.run_job(st.index, lambda: run_index(st.lib, st.index, stop=st.stop))
    return {"started": started}


class CombineRequest(BaseModel):
    out: str
    fix_dates: bool = True


@router.post("/combine")
def start_combine(req: CombineRequest, st: AppState = Depends(get_state)) -> dict[str, bool]:
    if st.index.running:
        raise HTTPException(409, "wait for indexing to finish")
    out = Path(req.out)
    if not out.is_absolute():
        raise HTTPException(400, "give an absolute output path")

    def job() -> None:
        result = combine(st.lib, out, fix_dates=req.fix_dates, progress=st.combine)
        st.combine.finish(**result)

    return {"started": st.run_job(st.combine, job)}
