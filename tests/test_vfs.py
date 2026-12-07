import zipfile
from pathlib import Path

from fbviewer.vfs import Reader, discover, iter_entries, normalize


def test_normalize_strips_wrapper_folders():
    assert normalize("facebook-user-123/your_facebook_activity/posts/x.json") == (
        "your_facebook_activity/posts/x.json"
    )
    assert normalize("/messages/inbox/a/message_1.json") == "messages/inbox/a/message_1.json"
    assert normalize("random/thing.txt") == "random/thing.txt"
    assert normalize("a\\messages\\inbox\\b.json") == "messages/inbox/b.json"


def test_discover_finds_zips_and_folders(fixture_src: Path):
    cs = {c.rel: c.kind for c in discover(fixture_src)}
    assert cs == {
        "facebook-testuser-2026-12-01-part1.zip": "zip",
        "facebook-testuser-2026-12-01-part2.zip": "zip",
        "older-export": "dir",
    }


def test_entries_are_export_relative(fixture_src: Path):
    (dir_c,) = [c for c in discover(fixture_src) if c.kind == "dir"]
    paths = {e.path for e in iter_entries(fixture_src, dir_c)}
    assert "messages/inbox/bobjones_abc123/message_1.json" in paths
    assert "photos_and_videos/OldAlbum_q/9102.jpg" in paths


def test_raw_span_reads_stored_entry_bytes(fixture_src: Path):
    zpath = fixture_src / "facebook-testuser-2026-12-01-part2.zip"
    member = "your_facebook_activity/posts/media/videos/7001.mp4"
    reader = Reader(fixture_src)
    span = reader.raw_span("zip", zpath.name, member)
    assert span is not None
    with zipfile.ZipFile(zpath) as zf:
        expected = zf.read(member)
    with open(span[0], "rb") as f:
        f.seek(span[1])
        assert f.read(len(expected)) == expected


def test_raw_span_none_for_deflated(fixture_src: Path):
    reader = Reader(fixture_src)
    member = "your_facebook_activity/messages/inbox/alicesmith_10001/videos/2001.mp4"
    assert reader.raw_span("zip", "facebook-testuser-2026-12-01-part1.zip", member) is None
