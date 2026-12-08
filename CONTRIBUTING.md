# Contributing

fb-data-viewer is a local, private viewer for one person's Facebook JSON data export
(often 50 GB+ across many zip parts). It indexes the export **in place**, without extracting
it, and serves a gallery, a Messenger viewer and full-text search on `127.0.0.1`. It is a
personal tool, so it has no packaging, auth, telemetry or multi-user features.

## Rules

1. **Never use a real export in development or tests.** Use only the synthetic fixture
   (`scripts/make_fixture.py`, `src/fbviewer/fixture.py`). Don't put real names, message
   text or paths in issues, tests or examples. If a bug depends on the real data's shape,
   redact the output first, for example a parse warning from `.fbviewer/index.log`.
2. **Source data is read-only.** Nothing may modify, move or delete files in the data
   directory except the `.fbviewer/` sidecar. `fbv combine` refuses to write inside it.
3. **Never read a whole zip or a whole video into memory.** All export I/O goes through
   `vfs.Reader` and streams in chunks. Listing reads only zip central directories.
4. **Nothing leaves the machine.** No network calls, analytics, CDN assets or remote fonts:
   the frontend must work offline. The server binds to `127.0.0.1` only, and serves only
   files that are in the index, by id. It never serves arbitrary paths.
5. `scripts/check.sh` must pass before a change counts as done.

## Commands

Run everything from the repo root. The first time, run `scripts/setup.sh`: it runs
`uv sync`, installs a repo-local Node in `.node/` if none is on PATH, and builds the
frontend. The scripts source `scripts/env.sh` to set PATH.

```bash
scripts/check.sh                      # ruff + format + pyright + pytest + svelte-check + build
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

To try the UI end to end, run `scripts/dev.sh` and open http://127.0.0.1:5173.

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
docs/ROADMAP.md            ideas deliberately not built yet: open an issue before building one
```

## Conventions

- **Parsers are pure**: `parse(path, data) -> ParseResult`, with no I/O and no DB access.
  URIs stay unresolved; `index/build.py` resolves them. A new data category needs a parser
  module, an entry in `index/parsers/registry.py`, a fixture case and tests.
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

## Review checklist

Before opening a pull request, check the change against this list:

1. **Privacy**: no real export paths in tests, scripts or examples; no network calls; the
   server stays on `127.0.0.1`; `/file` and `/thumb` serve by DB id only; logs carry no
   message text.
2. **Source safety**: nothing writes outside `.fbviewer/` in the data dir; combine writes to
   `.partial` and renames.
3. **Scale** (assume 50 GB+, hundreds of thousands of media files, millions of messages):
   streaming only; dedupe hashes only size/CRC collisions; no per-row queries inside loops
   over all media or messages; no unbounded lists in memory; API endpoints page their
   results and frontend views window them.
4. **Index correctness**: `PARSER_VERSION` / `SCHEMA_VERSION` bumped when needed; the build
   stays one transaction; paths stay relative.
5. **Tests**: new behaviour has a fixture case and tests, and `EXPECTED` is updated.
6. **Frontend**: `{@html}` only on escaped content; effects don't loop; fetches ignore stale
   responses.
