# Facebook export format notes

These are the parts of the export's JSON that the parsers rely on. Facebook changes the
format without notice. When the real export disagrees with these notes, the fix is a parser
change, a new fixture case and a `PARSER_VERSION` bump (see the `/add-parser` skill).

## General

- **Mojibake**: strings are UTF-8 bytes escaped as `\u00XX`, one Latin-1 character per
  byte. `text.fix_text` re-encodes them as Latin-1 and decodes them as UTF-8. It is applied
  to every string and key.
- **Timestamps**: messages use `timestamp_ms` (milliseconds); everything else uses
  `timestamp` or `creation_timestamp` (seconds). `text.to_seconds` accepts either. `0` means
  unknown.
- **URIs** (`"uri"`) are relative to the export root, for example
  `your_facebook_activity/messages/inbox/alice_10001/photos/123.jpg`.
  - Some are full URLs; those are ignored.
  - A media file may be in a different zip part from the JSON that references it.
- **Lists** are either bare JSON arrays or wrapped, as in `{"status_updates_v2": [...]}`,
  `{"videos_v2": [...]}` or `{"comments_v2": [...]}`. `parsers.common.top_list` handles both.

## Layouts

| Data | Newer (2022+) | Older |
|---|---|---|
| Messenger | `your_facebook_activity/messages/{inbox,archived_threads,filtered_threads,message_requests,e2ee_cutover}/<name_id>/message_N.json` | `messages/inbox/<name_id>/message_N.json` |
| Posts | `your_facebook_activity/posts/your_posts__check_ins__photos_and_videos_N.json` | `posts/your_posts_N.json` |
| Albums | `your_facebook_activity/posts/album/N.json` | `photos_and_videos/album/N.json` |
| Videos | `your_facebook_activity/posts/your_videos.json` | `photos_and_videos/your_videos.json` |
| Uncategorized photos | `your_facebook_activity/posts/your_uncategorized_photos.json` | `photos_and_videos/your_uncategorized_photos.json` |
| Comments | `your_facebook_activity/comments_and_reactions/comments.json` | `comments/comments.json` |
| Stories | `your_facebook_activity/stories/*.json` | `stories/*.json` |

## Messenger message

```json
{"sender_name": "...", "timestamp_ms": 0, "content": "...",
 "photos": [{"uri": "...", "creation_timestamp": 0}],
 "videos": [{"uri": "...", "creation_timestamp": 0, "thumbnail": {"uri": "..."}}],
 "gifs": [{"uri": "..."}], "audio_files": [{"uri": "..."}], "files": [{"uri": "..."}],
 "sticker": {"uri": "..."}, "share": {"link": "...", "share_text": "..."},
 "reactions": [{"reaction": "...", "actor": "..."}], "call_duration": 0, "is_unsent": false}
```

- Within a file, messages are newest first, and `message_1.json` is the newest chunk.
- Threads are merged across all their `message_N.json` files and sorted by time.
- The E2EE-style export uses different keys, and both forms are handled: `senderName`,
  `timestamp` (milliseconds), `text`, `media: [{uri}]`, `participants: ["name", ...]` and
  `threadName`.

## Media metadata

When present, `media_metadata.photo_metadata.exif_data[].taken_timestamp` (or the same
under `video_metadata`) is used instead of `creation_timestamp`, which is the upload time.

## Album to gallery source

Albums named "Profile pictures" or "Cover photos" (case-insensitive) get the gallery source
`profile`. All other albums get `albums`.
