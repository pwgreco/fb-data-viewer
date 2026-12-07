"""Synthetic Facebook export for tests and development. No real data, ever.

Layout produced in OUT_DIR:

  facebook-testuser-2026-12-01-part1.zip   new layout (your_facebook_activity/...)
  facebook-testuser-2026-12-01-part2.zip   media split from part1's JSON, an exact duplicate
                                            at the same path, a group thread whose photo is
                                            byte-identical to a post photo (cross-path dup)
  older-export/                             extracted folder, old layout
                                            (messages/, photos_and_videos/)

Every JPEG is padded to the same size so the dedupe phase has to tell same-size files
apart. Text uses FB's mojibake encoding. EXPECTED documents what an index should find.
"""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

JPEG_SIZE = 6000
ZIP_DATE = (2026, 12, 1, 0, 0, 0)

NEW = "your_facebook_activity"
ALICE = f"{NEW}/messages/inbox/alicesmith_10001"
CREW = f"{NEW}/messages/inbox/hikingcrew_10002"
OWNER = "Test User"

# 2019-06-15 12:00 UTC and friends
T2019 = 1560600000
T2020 = 1592222400
T2021 = 1623758400
T2022 = 1655294400
T2023 = 1686830400

EXPECTED = {
    "images": 8,  # A..H, the sticker is excluded from the gallery
    "videos": 2,
    "media": 10,
    "threads": 3,
    "dup_groups": 2,  # 5001.jpg in both parts; post photo == hiking crew photo
    "sources": {"messages": 3, "posts": 1, "albums": 3, "profile": 1, "videos": 1, "other": 1},
}


def moj(s: str) -> str:
    """Encode text the way Facebook's JSON export does (UTF-8 bytes as Latin-1 chars)."""
    return s.encode("utf-8").decode("latin-1")


def jpeg(color: tuple[int, int, int], exif_date: str | None = None) -> bytes:
    img = Image.new("RGB", (64, 48), color)
    for x in range(0, 64, 8):  # a little structure so it's not a flat frame
        img.putpixel((x, x % 48), (255 - color[0], 255 - color[1], 255 - color[2]))
    buf = io.BytesIO()
    if exif_date:
        exif = Image.Exif()
        exif.get_ifd(0x8769)[36867] = exif_date
        img.save(buf, "JPEG", quality=85, exif=exif.tobytes())
    else:
        img.save(buf, "JPEG", quality=85)
    data = buf.getvalue()
    assert len(data) < JPEG_SIZE, len(data)
    return data + b"\0" * (JPEG_SIZE - len(data))  # bytes after EOI are ignored by decoders


def png(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buf, "PNG")
    return buf.getvalue()


def mp4(color: str) -> bytes:
    import imageio_ffmpeg

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "v.mp4"
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=160x120:d=2:r=10",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-y",
                str(out),
            ],
            check=True,
            capture_output=True,
        )
        return out.read_bytes()


def _put(zf: zipfile.ZipFile, path: str, data: bytes | str | Any, stored: bool = False) -> None:
    if not isinstance(data, bytes | str):
        data = json.dumps(data, indent=1)
    if isinstance(data, str):
        data = data.encode()
    zi = zipfile.ZipInfo(path, ZIP_DATE)
    zi.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
    zf.writestr(zi, data)


def _write(base: Path, path: str, data: bytes | Any) -> None:
    p = base / path
    p.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data = json.dumps(data, indent=1).encode()
    p.write_bytes(data)


def make_fixture(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    img_a = jpeg((200, 40, 40))  # alice chat photo
    img_b = jpeg((40, 200, 40), "2020:06:15 10:30:00")  # post photo == hiking crew photo
    img_c = jpeg((40, 40, 200), "2021:06:15 09:00:00")  # summer album
    img_d = jpeg((200, 200, 40))  # summer album, no EXIF, lives in part2
    img_e = jpeg((200, 40, 200))  # profile picture
    img_f = jpeg((40, 200, 200))  # old-layout chat photo
    img_g = jpeg((120, 120, 120))  # old album
    img_h = jpeg((90, 30, 160), "2018:03:04 05:06:07")  # unreferenced: source "other"
    video_chat = mp4("orange")  # deflated in zip -> needs the video cache
    video_post = mp4("purple")  # stored in zip -> served straight from the zip

    p1 = out / "facebook-testuser-2026-12-01-part1.zip"
    with zipfile.ZipFile(p1, "w") as zf:
        _put(
            zf,
            f"{ALICE}/message_1.json",
            {
                "participants": [{"name": "Alice Smith"}, {"name": OWNER}],
                "messages": [
                    {
                        "sender_name": OWNER,
                        "timestamp_ms": (T2022 + 120) * 1000,
                        "content": moj("See you there! 😀"),
                        "reactions": [{"reaction": moj("❤"), "actor": "Alice Smith"}],
                    },
                    {
                        "sender_name": "Alice Smith",
                        "timestamp_ms": (T2022 + 60) * 1000,
                        "videos": [
                            {"uri": f"{ALICE}/videos/2001.mp4", "creation_timestamp": T2022 + 60}
                        ],
                    },
                    {
                        "sender_name": "Alice Smith",
                        "timestamp_ms": T2022 * 1000,
                        "sticker": {"uri": f"{NEW}/messages/stickers_used/sticker1.png"},
                    },
                ],
                "title": "Alice Smith",
                "thread_path": "inbox/alicesmith_10001",
            },
        )
        _put(
            zf,
            f"{ALICE}/message_2.json",
            {
                "participants": [{"name": "Alice Smith"}, {"name": OWNER}],
                "messages": [
                    {
                        "sender_name": OWNER,
                        "timestamp_ms": (T2021 + 30) * 1000,
                        "content": moj("Café tomorrow? The crème brûlée is unreal"),
                        "photos": [
                            {"uri": f"{ALICE}/photos/1001.jpg", "creation_timestamp": T2021 + 30}
                        ],
                    },
                    {
                        "sender_name": "Alice Smith",
                        "timestamp_ms": T2021 * 1000,
                        "content": "hey! long time no see",
                        "share": {"link": "https://example.com/article"},
                    },
                ],
                "title": "Alice Smith",
            },
        )
        _put(zf, f"{ALICE}/photos/1001.jpg", img_a)
        _put(zf, f"{ALICE}/videos/2001.mp4", video_chat)  # deflated on purpose
        _put(zf, f"{NEW}/messages/stickers_used/sticker1.png", png((250, 200, 0)))
        _put(
            zf,
            f"{NEW}/posts/your_posts__check_ins__photos_and_videos_1.json",
            [
                {
                    "timestamp": T2020,
                    "title": f"{OWNER} updated his status.",
                    "data": [{"post": moj("Beautiful hike today ⛰️")}],
                    "attachments": [
                        {
                            "data": [
                                {
                                    "media": {
                                        "uri": f"{NEW}/posts/media/YourPosts_abc/4001.jpg",
                                        "creation_timestamp": T2020,
                                        "media_metadata": {
                                            "photo_metadata": {
                                                "exif_data": [{"taken_timestamp": T2020 - 3600}]
                                            }
                                        },
                                    }
                                }
                            ]
                        }
                    ],
                },
                {"timestamp": T2023, "data": [{"post": moj("Café night ☕ with friends")}]},
            ],
        )
        _put(zf, f"{NEW}/posts/media/YourPosts_abc/4001.jpg", img_b, stored=True)
        _put(
            zf,
            f"{NEW}/posts/album/0.json",
            {
                "name": "Summer Trip",
                "photos": [
                    {
                        "uri": f"{NEW}/posts/media/SummerTrip_xyz/5001.jpg",
                        "creation_timestamp": T2021 + 86400,
                        "description": "Sunset at the lake",
                    },
                    {
                        "uri": f"{NEW}/posts/media/SummerTrip_xyz/5002.jpg",
                        "creation_timestamp": T2021 + 90000,
                    },
                ],
                "description": "A week away",
            },
        )
        _put(zf, f"{NEW}/posts/media/SummerTrip_xyz/5001.jpg", img_c, stored=True)
        _put(
            zf,
            f"{NEW}/posts/album/1.json",
            {
                "name": "Profile pictures",
                "photos": [
                    {
                        "uri": f"{NEW}/posts/media/ProfilePictures_p/6001.jpg",
                        "creation_timestamp": T2019,
                    }
                ],
            },
        )
        _put(zf, f"{NEW}/posts/media/ProfilePictures_p/6001.jpg", img_e, stored=True)
        _put(
            zf,
            f"{NEW}/posts/your_videos.json",
            {
                "videos_v2": [
                    {
                        "uri": f"{NEW}/posts/media/videos/7001.mp4",
                        "creation_timestamp": T2022 + 7200,
                        "description": "Waterfall clip",
                    },
                ]
            },
        )
        _put(
            zf,
            f"{NEW}/comments_and_reactions/comments.json",
            {
                "comments_v2": [
                    {
                        "timestamp": T2021 + 500,
                        "title": f"{OWNER} commented on Alice Smith's post.",
                        "data": [
                            {
                                "comment": {
                                    "timestamp": T2021 + 500,
                                    "comment": moj("Congrats!! 🎉 Naïve question: when?"),
                                    "author": OWNER,
                                }
                            }
                        ],
                    },
                ]
            },
        )

    p2 = out / "facebook-testuser-2026-12-01-part2.zip"
    with zipfile.ZipFile(p2, "w") as zf:
        _put(zf, f"{NEW}/posts/media/SummerTrip_xyz/5002.jpg", img_d, stored=True)
        _put(zf, f"{NEW}/posts/media/SummerTrip_xyz/5001.jpg", img_c, stored=True)  # exact dup
        _put(zf, f"{NEW}/posts/media/videos/7001.mp4", video_post, stored=True)
        _put(
            zf,
            f"{CREW}/message_1.json",
            {
                "participants": [{"name": "Alice Smith"}, {"name": "Carol White"}, {"name": OWNER}],
                "messages": [
                    {
                        "sender_name": "Carol White",
                        "timestamp_ms": (T2020 + 600) * 1000,
                        "content": "Great photo from the summit",
                        "photos": [
                            {"uri": f"{CREW}/photos/1101.jpg", "creation_timestamp": T2020 + 600}
                        ],
                    },
                    {
                        "sender_name": OWNER,
                        "timestamp_ms": (T2020 + 300) * 1000,
                        "content": "Who's in for the summit hike?",
                    },
                ],
                "title": "Hiking Crew",
            },
        )
        _put(zf, f"{CREW}/photos/1101.jpg", img_b)  # byte-identical to 4001.jpg

    old = out / "older-export"
    _write(
        old,
        "messages/inbox/bobjones_abc123/message_1.json",
        {
            "participants": [{"name": "Bob Jones"}, {"name": OWNER}],
            "messages": [
                {
                    "sender_name": "Bob Jones",
                    "timestamp_ms": (T2019 + 100) * 1000,
                    "content": "Throwback!",
                    "photos": [
                        {
                            "uri": "messages/inbox/bobjones_abc123/photos/9001.jpg",
                            "creation_timestamp": T2019 + 100,
                        }
                    ],
                },
                {
                    "sender_name": OWNER,
                    "timestamp_ms": (T2019 + 50) * 1000,
                    "content": moj("Zürich was fun"),
                },
            ],
            "title": "Bob Jones",
        },
    )
    _write(old, "messages/inbox/bobjones_abc123/photos/9001.jpg", img_f)
    _write(
        old,
        "photos_and_videos/album/0.json",
        {
            "name": "Old Album",
            "photos": [
                {"uri": "photos_and_videos/OldAlbum_q/9101.jpg", "creation_timestamp": T2019 + 5000}
            ],
        },
    )
    _write(old, "photos_and_videos/OldAlbum_q/9101.jpg", img_g)
    _write(old, "photos_and_videos/OldAlbum_q/9102.jpg", img_h)
    return out
