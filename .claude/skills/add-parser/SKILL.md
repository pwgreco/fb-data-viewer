---
name: add-parser
description: Workflow for supporting a new Facebook export data category, or a changed JSON shape, in fb-data-viewer — parser module, registry entry, fixture data, tests, docs and PARSER_VERSION bump. Use when the user reports a parse warning or unresolved media from their real export, or asks to index a new part of the export (e.g. reels, marketplace, group posts).
---

# Add or fix a parser

Never look at the user's real export. Work from what they paste. If you need more, ask for
the redacted JSON shape: keys and value types, with names and text replaced.

1. **Pin down the shape.** Write down the file path pattern (export-relative, e.g.
   `your_facebook_activity/reels/reels_1.json`) and the JSON structure. Add both to
   `docs/FB_EXPORT_FORMAT.md` in the same change.

2. **Parser module.** Create or edit `src/fbviewer/index/parsers/<category>.py` with
   `parse(path: str, data: Any) -> ParseResult`:
   - It must be pure: no I/O, DB, clock or logging. It receives JSON that has already been
     through the mojibake fix.
   - Reuse `parsers/common.py`: `top_list` for `{"x_v2": [...]}` wrappers, `media_ref` /
     `walk_media` for anything with a `uri`, and `text.to_seconds` for timestamps.
   - Emit `Post` (with `kind` and gallery `source`), `Album`, or `Thread`/`Message` records
     from `index/model.py`. Leave URIs unresolved.
   - If it needs a new gallery source, add it to `SOURCE_PRIORITY` in `index/build.py`,
     to `SOURCES` in `api/gallery.py` and to `SOURCE_LABELS` in `frontend/src/lib/api.ts`.
     If it needs a new search kind, add it to `KINDS` in `api/search.py` and to the kind
     list in `frontend/src/routes/Search.svelte`.

3. **Registry.** Add a `(regex, parse)` line to `PARSERS` in `index/registry.py`. Match
   both the old and the new layout paths if both exist. First match wins, so put specific
   patterns before general ones.

4. **Fixture.** Add a small, fake instance of the data to `src/fbviewer/fixture.py` in the
   right layout and zip part. Use `moj()` for any non-ASCII text. Update `EXPECTED`.

5. **Tests.**
   - Add unit tests for the parser in `tests/test_parsers.py`: the shape, timestamps,
     media URIs, and ignoring external `https://` URIs.
   - Add a registry routing assertion.
   - Add or adjust the counts in `tests/test_index.py` and `tests/test_api.py`.

6. **Bump `PARSER_VERSION`** in `src/fbviewer/index/build.py`, so existing indexes rebuild.

7. **Verify.** Run `scripts/check.sh`. Then ask the user to run `uv run fbv index <dir>` on
   their export and report `unresolved_uris` and any warnings in `.fbviewer/index.log`.
