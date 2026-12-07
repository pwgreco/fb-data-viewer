"""HTTP Range responses over a span of a file on disk (a loose file, a stored zip entry,
or a cached extracted video)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from fastapi import Request, Response
from fastapi.responses import StreamingResponse

CHUNK = 1 << 20
RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


def range_response(
    request: Request, path: Path, offset: int, size: int, media_type: str
) -> Response:
    start, end, status = 0, size - 1, 200
    header = request.headers.get("range")
    if header:
        m = RANGE_RE.match(header.strip())
        if not m or (not m.group(1) and not m.group(2)):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:  # suffix range: last N bytes
            start = max(0, size - int(m.group(2)))
        end = min(end, size - 1)
        if start > end or start >= size:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206
    length = end - start + 1

    def body() -> Iterator[bytes]:
        with open(path, "rb") as f:
            f.seek(offset + start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(CHUNK, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "private, max-age=86400",
    }
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(body(), status_code=status, headers=headers, media_type=media_type)
