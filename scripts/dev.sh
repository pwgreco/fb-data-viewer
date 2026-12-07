#!/usr/bin/env bash
# Dev loop against the synthetic fixture: backend with reload on :8765, Vite on :5173.
# Usage: scripts/dev.sh [data-dir]   (default: fixture-out/, generated if missing)
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh

DATA="${1:-fixture-out}"
if [ "$DATA" = "fixture-out" ] && [ ! -d fixture-out ]; then
  uv run python scripts/make_fixture.py fixture-out
fi

export FBV_DATA_DIR="$(cd "$DATA" && pwd)"
uv run uvicorn fbviewer.api.app:create_app_from_env --factory --reload --port 8765 \
  --reload-dir src &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
(cd frontend && npm run dev)
