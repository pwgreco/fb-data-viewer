from fbviewer.index.parsers import albums, comments, messages, posts, videos
from fbviewer.index.registry import parser_for


def test_registry_routes_paths():
    assert parser_for("your_facebook_activity/messages/inbox/a_1/message_1.json") is messages.parse
    assert parser_for("messages/archived_threads/a_1/message_3.json") is messages.parse
    assert parser_for("your_facebook_activity/posts/album/2.json") is albums.parse
    assert parser_for("photos_and_videos/album/0.json") is albums.parse
    assert parser_for("posts/your_posts_1.json") is posts.parse
    assert (
        parser_for("your_facebook_activity/posts/your_posts__check_ins__photos_and_videos_1.json")
        is posts.parse
    )
    assert parser_for("your_facebook_activity/posts/your_videos.json") is videos.parse
    assert parser_for("comments/comments.json") is comments.parse
    assert parser_for("personal_information/profile_information.json") is None


def test_messages_classic_format():
    res = messages.parse(
        "your_facebook_activity/messages/inbox/alice_1/message_1.json",
        {
            "participants": [{"name": "Alice"}, {"name": "Me"}],
            "title": "Alice",
            "messages": [
                {
                    "sender_name": "Alice",
                    "timestamp_ms": 1600000000000,
                    "content": "hi",
                    "photos": [{"uri": "x/photos/1.jpg", "creation_timestamp": 1600000000}],
                    "sticker": {"uri": "x/stickers/s.png"},
                    "reactions": [{"reaction": "👍", "actor": "Me"}],
                },
                {"sender_name": "Me", "timestamp_ms": 0, "content": "no timestamp: dropped"},
            ],
        },
    )
    (t,) = res.threads
    assert t.key == "inbox/alice_1" and t.folder == "inbox"
    assert t.participants == ["Alice", "Me"]
    (m,) = t.messages
    assert m.ts == 1600000000.0
    assert [(a.type, a.is_gallery) for a in m.attachments] == [("photo", True), ("sticker", False)]
    assert m.extra["reactions"] == [{"reaction": "👍", "actor": "Me"}]


def test_messages_e2ee_format():
    res = messages.parse(
        "messages/inbox/bob_2/message_1.json",
        {
            "participants": ["Bob", "Me"],
            "threadName": "Bob",
            "messages": [
                {
                    "senderName": "Bob",
                    "timestamp": 1600000000000,
                    "text": "yo",
                    "media": [{"uri": "m/a.mp4"}, {"uri": "m/b.jpg"}],
                }
            ],
        },
    )
    (t,) = res.threads
    assert t.title == "Bob" and t.participants == ["Bob", "Me"]
    assert t.messages[0].content == "yo"
    assert [a.type for a in t.messages[0].attachments] == ["video", "photo"]


def test_posts_text_and_media():
    res = posts.parse(
        "posts/your_posts_1.json",
        [
            {
                "timestamp": 1500000000,
                "data": [{"post": "hello"}],
                "attachments": [
                    {"data": [{"media": {"uri": "posts/media/a.jpg"}}]},
                    {"data": [{"external_context": {"url": "https://x"}}]},
                ],
            },
        ],
    )
    (p,) = res.posts
    assert p.text == "hello" and p.ts == 1500000000.0
    assert [m.uri for m in p.media] == ["posts/media/a.jpg"]
    assert p.media[0].ts == 1500000000.0  # falls back to the post time


def test_albums_profile_detection():
    assert (
        albums.parse("a/album/0.json", {"name": "Profile Pictures", "photos": []}).albums[0].source
        == "profile"
    )
    assert albums.parse("a/album/1.json", {"name": "Beach", "photos": []}).albums[0].source == (
        "albums"
    )


def test_media_prefers_exif_taken_time():
    res = albums.parse(
        "a/album/0.json",
        {
            "name": "x",
            "photos": [
                {
                    "uri": "a.jpg",
                    "creation_timestamp": 2000,
                    "media_metadata": {
                        "photo_metadata": {"exif_data": [{"taken_timestamp": 1000}]}
                    },
                }
            ],
        },
    )
    assert res.albums[0].media[0].ts == 1000.0


def test_external_uris_ignored():
    res = albums.parse(
        "a/album/0.json", {"name": "x", "photos": [{"uri": "https://scontent.example/a.jpg"}]}
    )
    assert res.albums[0].media == []
