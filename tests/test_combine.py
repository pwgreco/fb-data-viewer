import sqlite3
import zipfile
from pathlib import Path

import piexif
import pytest

from fbviewer.combine import CombineError, combine
from fbviewer.config import Library
from fbviewer.fixture import EXPECTED, T2021
from fbviewer.index import dedupe
from fbviewer.index.runner import run_index
from fbviewer.vfs import DEDUPE_MAP


class _RowConn(sqlite3.Connection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.row_factory = sqlite3.Row


ALICE_PHOTO = "your_facebook_activity/messages/inbox/alicesmith_10001/photos/1001.jpg"
POST_PHOTO = "your_facebook_activity/posts/media/YourPosts_abc/4001.jpg"
CREW_PHOTO = "your_facebook_activity/messages/inbox/hikingcrew_10002/photos/1101.jpg"


@pytest.fixture
def combined(fresh_dir: Path, tmp_path: Path) -> tuple[Library, Path]:
    lib = Library.open(fresh_dir)
    run_index(lib, make_thumbs=False)
    out = tmp_path / "out" / "combined.zip"
    combine(lib, out)
    return lib, out


def test_round_trip_same_content_no_dupes(combined, tmp_path: Path):
    _, out = combined
    lib2 = Library.open(out.parent)
    stats = run_index(lib2, make_thumbs=False)
    assert stats["media"] == EXPECTED["media"]
    assert stats["threads"] == EXPECTED["threads"]
    assert stats["unresolved_uris"] == 0
    assert dedupe.summary(sqlite3.connect(lib2.db_path, factory=_RowConn))["groups"] == 0

    conn = sqlite3.connect(lib2.db_path)
    assert conn.execute("SELECT COUNT(*) FROM files WHERE canonical_id != id").fetchone()[0] == 0
    # the hiking crew message still shows its (deduplicated) photo
    row = conn.execute(
        "SELECT COUNT(*) FROM media_refs r JOIN media m ON m.id = r.media_id"
        " WHERE r.context_type='message' AND r.source='messages'"
    ).fetchone()
    assert row[0] == 4  # alice photo, alice video, crew photo, bob photo
    conn.close()


def test_duplicates_left_out_and_mapped(fresh_dir: Path, tmp_path: Path):
    lib = Library.open(fresh_dir)
    run_index(lib, make_thumbs=False)
    out = tmp_path / "c.zip"
    result = combine(lib, out)
    assert result["duplicates_skipped"] == 2  # same-path copy + cross-path copy
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        assert names.count("your_facebook_activity/posts/media/SummerTrip_xyz/5001.jpg") == 1
        assert POST_PHOTO in names and CREW_PHOTO not in names
        import json

        assert json.loads(zf.read(DEDUPE_MAP)) == {CREW_PHOTO: POST_PHOTO}
        assert "combine_report.txt" in names


def test_media_stored_json_deflated(combined):
    _, out = combined
    with zipfile.ZipFile(out) as zf:
        for zi in zf.infolist():
            if zi.filename.endswith((".jpg", ".mp4", ".png")):
                assert zi.compress_type == zipfile.ZIP_STORED, zi.filename
            elif zi.filename.endswith(".json"):
                assert zi.compress_type == zipfile.ZIP_DEFLATED, zi.filename


def test_exif_added_only_where_missing(combined):
    _, out = combined
    with zipfile.ZipFile(out) as zf:
        alice = piexif.load(zf.read(ALICE_PHOTO))
        assert alice["Exif"][piexif.ExifIFD.DateTimeOriginal] == b"2021:06:15 12:00:30"
        post = piexif.load(zf.read(POST_PHOTO))
        assert post["Exif"][piexif.ExifIFD.DateTimeOriginal] == b"2020:06:15 10:30:00"


def test_entry_dates_are_fb_dates(combined):
    _, out = combined
    with zipfile.ZipFile(out) as zf:
        assert zf.getinfo(ALICE_PHOTO).date_time == (2021, 6, 15, 12, 0, 30)
        assert T2021 + 30 == 1623758430


def test_no_fix_dates_copies_bytes(fresh_dir: Path, tmp_path: Path):
    lib = Library.open(fresh_dir)
    run_index(lib, make_thumbs=False)
    out = tmp_path / "plain.zip"
    combine(lib, out, fix_dates=False)
    with (
        zipfile.ZipFile(out) as zf,
        zipfile.ZipFile(fresh_dir / "facebook-testuser-2026-12-01-part1.zip") as src,
    ):
        assert zf.read(ALICE_PHOTO) == src.read(ALICE_PHOTO)


def test_refuses_output_inside_data_dir(fresh_dir: Path):
    lib = Library.open(fresh_dir)
    run_index(lib, make_thumbs=False)
    with pytest.raises(CombineError, match="outside"):
        combine(lib, fresh_dir / "combined.zip")
