from fastapi.testclient import TestClient

from fbviewer.fixture import EXPECTED


def test_gallery_paging_and_filters(client: TestClient):
    r = client.get("/api/gallery", params={"limit": 4}).json()
    assert r["total"] == EXPECTED["media"] and len(r["items"]) == 4
    ts = [i["ts"] or 0 for i in client.get("/api/gallery").json()["items"]]
    assert ts == sorted(ts, reverse=True)
    assert client.get("/api/gallery", params={"type": "video"}).json()["total"] == 2
    r = client.get("/api/gallery", params={"source": "albums,profile"}).json()
    assert r["total"] == 4


def test_timeline_buckets_cover_total(client: TestClient):
    r = client.get("/api/gallery/timeline").json()
    assert r["total"] == EXPECTED["media"]
    assert sum(b["count"] for b in r["buckets"]) == r["total"]
    assert r["buckets"][0]["ym"] == "2022-06" and r["buckets"][0]["offset"] == 0
    offsets = [b["offset"] for b in r["buckets"]]
    assert offsets == sorted(offsets)


def test_sources(client: TestClient):
    got = {s["source"]: s["count"] for s in client.get("/api/gallery/sources").json()}
    assert got == EXPECTED["sources"]


def _media_by_path(client: TestClient, needle: str) -> dict:
    for item in client.get("/api/gallery").json()["items"]:
        d = client.get(f"/api/media/{item['id']}").json()
        if any(needle in loc["path"] for loc in d["locations"]):
            return d
    raise AssertionError(needle)


def test_media_detail_links_back_to_thread_and_post(client: TestClient):
    d = _media_by_path(client, "4001.jpg")
    types = {c["type"] for c in d["contexts"]}
    assert types == {"post", "message"}
    msg = next(c for c in d["contexts"] if c["type"] == "message")
    assert msg["thread_title"] == "Hiking Crew" and msg["message_id"]
    assert len(d["locations"]) == 2  # also in another place


def test_stored_video_range_request(client: TestClient):
    d = _media_by_path(client, "7001.mp4")
    full = client.get(f"/file/{d['file_id']}")
    assert full.status_code == 200 and full.headers["accept-ranges"] == "bytes"
    r = client.get(f"/file/{d['file_id']}", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206
    assert r.headers["content-range"] == f"bytes 10-19/{len(full.content)}"
    assert r.content == full.content[10:20]


def test_deflated_video_served_via_cache_with_ranges(client: TestClient, indexed):
    d = _media_by_path(client, "2001.mp4")
    r = client.get(f"/file/{d['file_id']}", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert any(indexed.video_cache_dir.iterdir())


def test_bad_range_rejected(client: TestClient):
    d = _media_by_path(client, "7001.mp4")
    assert (
        client.get(f"/file/{d['file_id']}", headers={"Range": "bytes=999999999-"}).status_code
        == 416
    )


def test_thumb_and_unknown_ids(client: TestClient):
    item = client.get("/api/gallery", params={"limit": 1}).json()["items"][0]
    r = client.get(f"/thumb/{item['id']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert client.get("/thumb/999999").status_code == 404
    assert client.get("/file/999999").status_code == 404


def test_threads_and_message_paging(client: TestClient):
    r = client.get("/api/threads").json()
    assert r["owner"] == "Test User"
    alice = next(t for t in r["threads"] if t["title"] == "Alice Smith")
    page = client.get(f"/api/threads/{alice['id']}/messages", params={"limit": 2}).json()
    assert len(page["messages"]) == 2 and page["has_older"] and not page["has_newer"]
    older = client.get(
        f"/api/threads/{alice['id']}/messages",
        params={"before": page["messages"][0]["id"], "limit": 10},
    ).json()
    assert len(older["messages"]) == 3 and not older["has_older"]
    all_msgs = older["messages"] + page["messages"]
    assert [m["ts"] for m in all_msgs] == sorted(m["ts"] for m in all_msgs)
    mid = all_msgs[2]["id"]
    around = client.get(
        f"/api/threads/{alice['id']}/messages", params={"around": mid, "limit": 2}
    ).json()
    assert [m["id"] for m in around["messages"]] == [all_msgs[1]["id"], mid]


def test_message_attachments_enriched(client: TestClient):
    alice = next(
        t for t in client.get("/api/threads").json()["threads"] if t["title"] == "Alice Smith"
    )
    msgs = client.get(f"/api/threads/{alice['id']}/messages").json()["messages"]
    atts = [a for m in msgs for a in m.get("attachments", [])]
    by_type = {a["type"]: a for a in atts}
    assert "media_id" in by_type["photo"] and "media_id" in by_type["video"]
    assert "media_id" not in by_type["sticker"] and by_type["sticker"]["mime"] == "image/png"


def test_search_finds_fixed_mojibake_with_prefix(client: TestClient):
    r = client.get("/api/search", params={"q": "creme brul"}).json()
    (hit,) = r["results"]
    assert hit["kind"] == "message" and hit["thread_title"] == "Alice Smith"
    assert "\x02" in hit["snippet"]


def test_search_filters(client: TestClient):
    assert len(client.get("/api/search", params={"q": "cafe"}).json()["results"]) == 2
    r = client.get("/api/search", params={"q": "cafe", "kind": "post"}).json()
    assert [h["kind"] for h in r["results"]] == ["post"]
    r = client.get("/api/search", params={"q": "summit", "person": "carol"}).json()
    assert len(r["results"]) == 1
    r = client.get("/api/search", params={"q": "cafe", "from": "2023-01-01"}).json()
    assert len(r["results"]) == 1
    assert client.get("/api/search", params={"q": "!!!"}).json()["results"] == []
    assert client.get("/api/search", params={"q": 'quote" OR x'}).status_code == 200


def test_status(client: TestClient):
    s = client.get("/api/status").json()
    assert s["counts"]["media"] == EXPECTED["media"]
    assert s["dupes"]["groups"] == EXPECTED["dup_groups"]
