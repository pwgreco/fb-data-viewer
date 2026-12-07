#!/usr/bin/env bash
# The gate for "done": lint, format, types, tests, frontend type-check + build.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh

uv run ruff check
uv run ruff format --check
uv run pyright
uv run pytest
(cd frontend && npm run check && npm run build)
echo "check.sh: all green"
