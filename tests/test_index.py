import sqlite3
from pathlib import Path

from fbviewer import db
from fbviewer.config import Library
from fbviewer.fixture import EXPECTED
from fbviewer.index.runner import run_index


def q(lib: Library, sql: str, *args):
    conn = sqlite3.connect(lib.db_path)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def test_counts_match_fixture(indexed: Library):
    assert q(indexed, "SELECT COUNT(*) FROM media")[0][0] == EXPECTED["media"]
    assert q(indexed, "SELECT COUNT(*) FROM media WHERE kind='image'")[0][0] == EXPECTED["images"]
    assert q(indexed, "SELECT COUNT(*) FROM media WHERE kind='video'")[0][0] == EXPECTED["videos"]
    assert q(indexed, "SELECT COUNT(*) FROM threads")[0][0] == EXPECTED["threads"]
    sources = dict(q(indexed, "SELECT source, COUNT(*) FROM media GROUP BY source"))
    assert sources == EXPECTED["sources"]


def test_sticker_not_in_gallery(indexed: Library):
    rows = q(indexed, "SELECT f.path FROM media m JOIN files f ON f.id = m.file_id")
    assert not any("stickers_used" in r[0] for r in rows)


def test_dedupe_groups_exact_copies(indexed: Library):
    groups = q(
        indexed,
        "SELECT canonical_id, GROUP_CONCAT(path, '|') FROM files"
        " GROUP BY canonical_id HAVING COUNT(*) > 1",
    )
    assert len(groups) == EXPECTED["dup_groups"]
    joined = sorted(g[1] for g in groups)
    assert any("4001.jpg" in g and "1101.jpg" in g for g in joined)  # cross-path
    assert any(g.count("5001.jpg") == 2 for g in joined)  # same path in two parts


def test_same_size_different_files_not_grouped(indexed: Library):
    # Every fixture JPEG is padded to one size; only real copies may share a canonical.
    rows = q(indexed, "SELECT COUNT(DISTINCT canonical_id) FROM files WHERE path LIKE '%.jpg'")
    jpgs = q(indexed, "SELECT COUNT(*) FROM files WHERE path LIKE '%.jpg'")[0][0]
    assert rows[0][0] == jpgs - 2


def test_dup_count_on_media(indexed: Library):
    rows = dict(
        q(indexed, "SELECT f.path, m.dup_count FROM media m JOIN files f ON f.id=m.file_id")
    )
    assert rows["your_facebook_activity/posts/media/YourPosts_abc/4001.jpg"] == 2


def test_mojibake_fixed_in_index(indexed: Library):
    bodies = [r[0] for r in q(indexed, "SELECT body FROM search_fts")]
    assert "Café tomorrow? The crème brûlée is unreal" in bodies


def test_unreferenced_photo_dated_from_exif(indexed: Library):
    (ts,) = q(
        indexed,
        "SELECT m.ts FROM media m JOIN files f ON f.id=m.file_id WHERE f.path LIKE '%9102.jpg'",
    )[0]
    assert ts == 1520139967.0  # 2018-03-04 05:06:07 UTC


def test_messages_ordered_and_owner(indexed: Library):
    ts = [r[0] for r in q(indexed, "SELECT ts FROM messages WHERE thread_id=1 ORDER BY id")]
    assert ts == sorted(ts)
    assert q(indexed, "SELECT value FROM meta WHERE key='owner_name'")[0][0] == "Test User"


def test_all_thumbnails_made(indexed: Library):
    assert q(indexed, "SELECT COUNT(*) FROM media WHERE thumb_status != 1")[0][0] == 0


def test_incremental_reindex_skips_unchanged(fresh_dir: Path):
    lib = Library.open(fresh_dir)
    run_index(lib, make_thumbs=False)
    zip_files = q(
        lib,
        "SELECT f.id, f.sha256 FROM files f JOIN containers c ON c.id=f.container_id"
        " WHERE c.kind='zip' ORDER BY f.id",
    )
    conn = db.init(lib.db_path)
    sig = db.get_meta(conn, "built_sig")
    conn.close()

    stats = run_index(lib, make_thumbs=False)
    assert "media" not in stats  # nothing changed: no rebuild

    (fresh_dir / "older-export" / "photos_and_videos" / "OldAlbum_q" / "new.jpg").write_bytes(
        (fresh_dir / "older-export" / "photos_and_videos" / "OldAlbum_q" / "9101.jpg").read_bytes()
    )
    stats = run_index(lib, make_thumbs=False)
    assert stats["media"] == EXPECTED["media"]  # the new file is a duplicate of 9101.jpg
    assert (
        q(
            lib,
            "SELECT f.id, f.sha256 FROM files f JOIN containers c ON c.id=f.container_id"
            " WHERE c.kind='zip' ORDER BY f.id",
        )
        == zip_files
    )  # zips not rescanned
    conn = db.init(lib.db_path)
    assert db.get_meta(conn, "built_sig") != sig
    conn.close()
