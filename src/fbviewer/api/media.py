"""Serving file bytes and thumbnails. Only files present in the index can be served."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse

from ..index import thumbs
from ..text import ext_of, mime_of
from .ranges import range_response
from .state import AppState, get_conn, get_state

router = APIRouter()


@router.get("/file/{file_id}")
def file(
    file_id: int,
    request: Request,
    conn: sqlite3.Connection = Depends(get_conn),
    st: AppState = Depends(get_state),
) -> Response:
    f = conn.execute(
        "SELECT f.member, f.path, f.size, f.kind, f.sha256, c.kind AS ckind, c.rel"
        " FROM files f JOIN containers c ON c.id = f.container_id WHERE f.id=?",
        (file_id,),
    ).fetchone()
    if f is None:
        raise HTTPException(404)
    mime = mime_of(f["path"])
    span = st.reader.raw_span(f["ckind"], f["rel"], f["member"])
    if span:
        return range_response(request, span[0], span[1], f["size"], mime)
    if f["kind"] in ("video", "audio"):
        key = f["sha256"] or f"f{file_id}-{f['size']}"
        cached = st.cache.get(key, ext_of(f["path"]), st.reader, f["ckind"], f["rel"], f["member"])
        return range_response(request, cached, 0, cached.stat().st_size, mime)
    data = st.reader.read(f["ckind"], f["rel"], f["member"])
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/thumb/{media_id}")
def thumb(
    media_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    st: AppState = Depends(get_state),
) -> Response:
    m = conn.execute("SELECT thumb_key, thumb_status FROM media WHERE id=?", (media_id,)).fetchone()
    if m is None:
        raise HTTPException(404)
    path = thumbs.thumb_path(st.lib.thumbs_dir, m["thumb_key"])
    if not path.exists() and m["thumb_status"] != 2:
        thumbs.make_thumb(conn, st.reader, st.lib.thumbs_dir, st.lib.tmp_dir, media_id)
    if not path.exists():
        raise HTTPException(404, "no thumbnail")
    return FileResponse(
        path, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"}
    )
