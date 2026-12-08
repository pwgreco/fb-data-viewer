# fb-data-viewer

A private, local viewer for your Facebook data export (JSON format). Point it at the folder
holding the zip parts, extracted folders, or both, and browse your data in a web browser.
Nothing is uploaded anywhere, and the original zips are never modified or extracted.

- **Gallery**: every photo and video from posts, albums, profile pictures, stories and
  Messenger.
  - Filter by source or by type (photos / videos).
  - Jump through the years with a timeline scrubber.
  - Open any item full screen. The lightbox shows its caption and date, and links back to
    the conversation or post it came from.
- **Messenger**: every conversation as a chat, with photos, videos, voice messages,
  stickers and reactions.
- **Search**: full text across messages, posts and comments, with filters for person and
  date. Accents are ignored.
- **Duplicates**: byte-identical files (the same photo in two zip parts, or in a later
  re-export) are found and shown once.
- **Combined archive**: one zip with Facebook's folder layout, all parts merged and
  duplicates removed. Photos without capture dates get them from Facebook's records.

## Setup

Requires [uv](https://docs.astral.sh/uv/). Node is installed locally if it's missing, and
ffmpeg comes bundled.

```bash
scripts/setup.sh
```

## Use

```bash
uv run fbv serve /path/to/facebook-export-folder
```

This opens http://127.0.0.1:8765. The first run indexes the export in the background:
it lists the zips, finds duplicates, parses the JSON and makes thumbnails. The index
lives in a hidden `.fbviewer/` folder inside the export folder, so later runs start
instantly and only pick up what changed.

Other commands:

```bash
uv run fbv index  <dir> [--rebuild]       # index without starting the viewer
uv run fbv status <dir>                   # what's indexed
uv run fbv dupes  <dir> [--list]          # duplicate summary
uv run fbv combine <dir> --out ~/facebook-combined.zip   # merged, de-duplicated zip
uv run fbv cache clear <dir>              # empty the video cache
```

Write the combined zip **outside** the export folder.

Videos stored compressed inside the zips are extracted the first time you play them, into
a size-capped cache (10 GB by default; change it with `--video-cache-gb` or the
`FBV_VIDEO_CACHE_GB` environment variable). Seeking is instant after that.

## Stopping the process

```bash
lsof -i :8765           # to find the process id (PID)
kill <your-PID-here>    # to stop the local server
```

## Development

See [CLAUDE.md](CLAUDE.md) for commands and conventions, and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how it works. `scripts/check.sh` must
pass before a change counts as done. Tests use a generated, synthetic export only.

## License

Copyright (C) 2026 Paul Greco. Licensed under the
[GNU Affero General Public License v3.0 or later](LICENSE). If you distribute a modified
version, or let others use one over a network, you must make its source available under
the same license.

This project is not affiliated with, endorsed by or sponsored by Meta Platforms, Inc.
Facebook and Messenger are trademarks of Meta Platforms, Inc.
