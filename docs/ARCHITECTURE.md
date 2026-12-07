# Architecture

## Goals and constraints

- The input is one person's Facebook **JSON** export: 50 GB+, split across many zip
  parts, possibly mixed with already-extracted folders and later re-exports.
- **Read in place**: the export is never extracted wholesale. The only writes go to the
  `.fbviewer/` sidecar inside the data directory (index, thumbnails, video cache, log).
  Because of that, the index travels with the data, for example on an external drive.
- Local only: FastAPI on `127.0.0.1`, with the built Svelte SPA served by the same process.

## Pipeline

```
data dir ──► vfs.discover ──► scan ──► dedupe ──► build (parse) ──► thumbs
               (containers)    files    sha256/      threads, messages,   .webp
                                        canonical    posts, albums, media,
                                                     media_refs, search_fts
```

| Phase | Module | Incremental? | Notes |
|---|---|---|---|
| scan | `index/scan.py` | per container | Fingerprint = kind + size + mtime. Unchanged containers keep their `files` rows and their hashes. |
| dedupe | `index/dedupe.py` | per file | Hashes only files whose size collides with another file's. Among zip entries, only those whose CRC32 also collides. `canonical_id` = the lowest id with the same sha256. |
| build | `index/build.py` | all-or-nothing | Runs when the containers/dedupe signature or `PARSER_VERSION` changes. Rebuilds every derived table in one transaction, so readers see the old index until it commits. Message threads are parsed and inserted one at a time to bound memory. |
| thumbs | `index/thumbs.py` | per media item | Runs in the background. Images use Pillow, which also reads the EXIF date and dimensions. Videos use FB's own thumbnail when one is referenced, otherwise a frame grabbed with ffmpeg (via imageio-ffmpeg). `/thumb/{id}` also generates thumbnails on demand. |

`index/runner.py` runs the phases in order. The server runs it in a background thread at
startup and on "Re-scan". Progress lives in a shared `Progress` object exposed at
`/api/status`.

## Virtual filesystem (`vfs.py`)

- **Containers**: every `*.zip` under the data dir, plus loose files grouped by their
  top-level folder (`.` for files directly in the root). Hidden files and `.fbviewer/` are
  skipped.
- **Export-relative paths**: `normalize()` cuts each path at the first known FB top-level
  folder (`your_facebook_activity`, `messages`, `photos_and_videos`, …). That removes any
  wrapper folder a zip or a copy added, so all parts of one export share one namespace.
- **Path winners**: the same path can exist in several containers (for example when a
  re-export overlaps an older one). The build phase uses the copy from the most recently
  modified container.
- **raw_span**: for loose files and stored (uncompressed) zip entries, this gives the byte
  offset of the data on disk, so `/file/{id}` can serve HTTP Range requests straight from
  the zip. Compressed videos and audio are instead extracted once into the LRU cache in
  `video_cache.py`.

## Data model (see `schema.sql`)

- `containers` and `files` (with `sha256` and `canonical_id`): the physical layer.
- `media`: one row per **canonical** image or video file.
  - `source` (the gallery filter) and the caption come from the highest-priority reference
    (`SOURCE_PRIORITY` in build.py).
  - `ts` is the best known capture or creation time: EXIF data in the JSON, FB timestamps,
    or the file's own EXIF for unreferenced files.
  - `dup_count` is how many files share the same content.
- `media_refs`: every place a media item is referenced (message, post, album). This is what
  lets the lightbox link back to the thread or post.
- `threads` and `messages`:
  - Message ids increase with time within a thread.
  - `extra` is JSON holding attachments (as canonical file ids), reactions, shares and call
    info.
- `posts` (posts, comments, stories, video descriptions) and `albums`.
- `search_fts`: FTS5 (`unicode61 remove_diacritics 2`) over message, post and comment text.

Files referenced only as stickers or as FB video thumbnails are left out of the gallery.
Media files that no JSON references still appear, with source `other`.

## URI resolution

The URIs in the JSON are export-relative. `build.Resolver` tries, in order:

1. the exact normalized path;
2. the `fbviewer_dedupe_map.json` that a combined archive carries;
3. the file with the same basename that shares the longest run of trailing folders.

Unresolved URIs are counted in the build stats and logged.

## Combine (`combine.py`)

Writes one zip that keeps FB's own folder tree:

- **One copy per distinct content**, using the canonical file's own path when possible.
- **Compression**: media is `ZIP_STORED`; JSON is deflated.
- **Dates**: for media, each entry's date is the FB date. JPEGs that lack EXIF
  `DateTimeOriginal` get it inserted losslessly.
- **Removed duplicates** are recorded in `fbviewer_dedupe_map.json`, so references still
  resolve when the output is indexed.
- **Path conflicts** (same path, different bytes) are listed in `combine_report.txt`.

The zip is written to `<out>.partial` and then renamed. Combine refuses to write inside the
data dir and checks free space first.

## API

| Route | Purpose |
|---|---|
| `GET /api/gallery?offset&limit&source&type` | Offset paging. The total is known, which is what the virtualized grid needs. |
| `GET /api/gallery/timeline` | Month buckets with offsets, for the scrubber. |
| `GET /api/gallery/sources` | Item counts per source. |
| `GET /api/media/{id}` | Contexts (thread, post, album) and every file location. |
| `GET /api/threads`, `/api/threads/{id}`, `/api/threads/{id}/messages?before\|after\|around` | Messenger. |
| `GET /api/search?q&kind&person&from&to&sort` | FTS5 search. Snippet highlights are marked with `\x02`/`\x03`. |
| `GET /api/status`, `POST /api/index`, `POST /api/combine` | Background jobs. |
| `GET /file/{file_id}`, `GET /thumb/{media_id}` | File bytes (Range-capable) and thumbnails. |

## Frontend

Svelte 5 + Vite + TypeScript, with a hash router (`lib/router.svelte.ts`).

- **Status poller** (`lib/status.svelte.ts`): global. It bumps `app.version` when a build
  finishes, and views watch that to reload.
- **Gallery**: virtualizes rows and fetches 200-item pages by offset as they scroll into
  view. The scrubber maps month buckets to scroll positions.
- **`Lightbox`**: works over any list through a `load(i) -> media id` callback, either
  gallery pages or a thread's attachments.
