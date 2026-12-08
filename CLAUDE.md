# fb-data-viewer

A local, private viewer for one person's **Facebook JSON data export** (50 GB+ across many
zip parts). Point it at any directory of zips and/or extracted export folders. It indexes
them **in place** (it never extracts them wholesale), then serves on `127.0.0.1` a gallery
of every photo and video, a Messenger viewer and full-text search. It also finds exact
duplicate files and can write one merged, de-duplicated zip (`fbv combine`).

It is a personal tool: no packaging, auth, telemetry or multi-user concerns.

## Rules

1. **Never open, list, read or ask for the user's real export.** Develop and test only
   against the synthetic fixture (`scripts/make_fixture.py`, `src/fbviewer/fixture.py`). If
   the real data's shape matters, ask the user to run a command and paste the redacted
   output, for example a parse warning from `.fbviewer/index.log`.
2. **No AI or code attribution** in commits, PR titles or descriptions, PR comments or
   commit comments: no `Co-Authored-By: Claude`, no "Generated with Claude Code", no
   session links.
3. **Source data is read-only.** Nothing may modify, move or delete files in the data
   directory except the `.fbviewer/` sidecar. `fbv combine` refuses to write inside it.
4. **Never read a whole zip or a whole video into memory.** All export I/O goes through
   `vfs.Reader` and streams in chunks. Listing reads only zip central directories.
5. The server binds to `127.0.0.1` only, and serves only files that are in the index, by id.
   It never serves arbitrary paths.
6. Run `scripts/check.sh` before declaring work done.

## Commands

Run everything from the repo root. The first time, run `scripts/setup.sh`: it runs uv sync,
installs a repo-local Node in `.node/` if none is on PATH, and builds the frontend. The
scripts source `scripts/env.sh` to set PATH.

```bash
scripts/check.sh                      # ruff + format + pyright + pytest + svelte-check + build: the "done" gate
uv run pytest                         # backend tests (generates the fixture in a tmp dir)
uv run pytest tests/test_api.py -k search
scripts/dev.sh                        # backend :8765 (reload) + Vite :5173, on fixture-out/ (auto-generated)
uv run python scripts/make_fixture.py fixture-out    # (re)generate the fixture
uv run fbv serve <dir>                # the real app: indexes in the background, UI on :8765
uv run fbv index <dir> [--rebuild]    # index only; --rebuild discards .fbviewer/index.db
uv run fbv status <dir>
uv run fbv dupes <dir> [--list]
uv run fbv combine <dir> --out /elsewhere/combined.zip [--no-fix-dates]
(source scripts/env.sh && cd frontend && npm run check)   # svelte-check only
```

## Layout

```
src/fbviewer/
  vfs.py          union virtual FS over zips + folders; path normalization; raw_span for Range
  text.py         FB JSON quirks: mojibake fix, ms/s timestamps, file kinds and mime types
  config.py       Library = data dir + .fbviewer/ sidecar paths
  db.py, schema.sql   SQLite (WAL, FTS5). Bump SCHEMA_VERSION when schema.sql changes
  index/          pipeline: scan -> dedupe -> build (parse) -> thumbs; runner.py runs it
    parsers/      one pure module per FB data category; registry.py maps paths to parsers
  api/            FastAPI routers: gallery, messages, search, status, media (file/thumb)
  combine.py      merged, de-duplicated zip writer
  video_cache.py  LRU cache for videos in *compressed* zip entries (stored ones stream directly)
  fixture.py      synthetic export; EXPECTED holds the counts the tests assert
  static/         built frontend (gitignored; produced by `npm run build`)
frontend/         Svelte 5 + Vite + TS, hash router; routes/ = pages, lib/ = shared
tests/            pytest; conftest builds one shared indexed fixture and private copies
docs/ARCHITECTURE.md       pipeline, data model, design decisions: read before structural changes
docs/FB_EXPORT_FORMAT.md   what we know of the export's JSON shapes
docs/ROADMAP.md            ideas deliberately NOT built yet: ask before building any of them
```

## Conventions

- **Parsers are pure**: `parse(path, data) -> ParseResult`, with no I/O and no DB access.
  URIs stay unresolved; `index/build.py` resolves them. For a new data category, use the
  `/add-parser` skill.
- The build phase is all-or-nothing. It rebuilds every derived table in one transaction
  when the files signature or `PARSER_VERSION` changes. **Bump `PARSER_VERSION`** in
  `index/build.py` whenever parser output changes, so existing indexes get rebuilt.
- Paths in the DB are **export-relative** (`vfs.normalize`), and containers are stored
  **relative to the data dir**, so a library can move between machines and drives.
- There is one indexed library per data dir. The API opens a fresh SQLite connection per
  request; FastAPI may use it from more than one thread (`check_same_thread=False`).
- Python: 3.12+, ruff (line length 100), pyright standard, type hints everywhere.
- Frontend: Svelte 5 runes (`$state`, `$derived`, `$effect`, `$props`), no UI library.
  Anything rendered with `{@html}` must be escaped first (see `snippetHtml`).
- When the fixture changes, keep `EXPECTED` in `fixture.py` in sync: tests depend on exact
  counts.
- To try the UI end to end, use the `/run-dev` skill. After non-trivial changes, use the
  `reviewer` agent: it checks diffs for privacy, memory and data-safety problems.
