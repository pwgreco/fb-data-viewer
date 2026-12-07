---
name: run-dev
description: Launch fb-data-viewer against the synthetic fixture and check a change in the real UI (gallery, lightbox, Messenger, search, status, combine). Use when asked to run, preview or screenshot the app, or to confirm a frontend/API change works end to end.
---

# Run the app on the fixture

Always use the synthetic fixture, never the user's real export.

1. **Build what changed.**
   - Frontend changes: `source scripts/env.sh && (cd frontend && npm run build)`.
     Alternatively, use the dev server in step 3.
   - Backend changes need no build step.

2. **Fresh fixture** (regenerate it if `fixture.py` changed):
   ```bash
   rm -rf fixture-out && uv run python scripts/make_fixture.py fixture-out
   ```

3. **Start the app.** Run it in the background, and pick a free port if 8765 is taken.
   - Built UI on one port:
     `uv run fbv serve fixture-out --no-browser --port 8765`.
   - Hot reload: `scripts/dev.sh`. It runs the backend on :8765 and Vite on :5173; open
     :5173.

   Indexing the fixture takes about a second. `curl -s localhost:8765/api/status` should
   show `"phase": "done"` and `counts.media == 10`.

4. **Exercise it.**
   - API: `curl` the routes listed in docs/ARCHITECTURE.md.
   - UI: if a browser tool is available, open `http://127.0.0.1:8765/#/gallery`. The
     routes are `#/gallery`, `#/messages/<id>?m=<message id>`, `#/search?q=...` and
     `#/status`.
   - Headless check: Playwright with Chromium works in a scratch venv. On WSL without root,
     the missing `libnspr4`/`libnss3`/`libasound2` can be fetched with `apt-get download`,
     unpacked with `dpkg -x` into a scratch dir and put on `LD_LIBRARY_PATH`.

5. **Stop the server** by its PID (e.g. from `pgrep -f "fbv serve fixture-out"` in a
   separate command). Do not run `pkill -f` with a pattern that also matches your own
   shell command line. Delete `fixture-out/` if you regenerated it only for this check.
