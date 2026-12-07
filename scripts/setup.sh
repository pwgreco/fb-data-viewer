#!/usr/bin/env bash
# One-time setup: Python deps (uv), repo-local Node (if none on PATH), frontend deps.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh

command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
uv sync

if ! command -v node >/dev/null; then
  echo "No node on PATH: installing a repo-local Node LTS into .node/"
  uvx nodeenv --node=lts --prebuilt .node
  export PATH="$PWD/.node/bin:$PATH"
fi

(cd frontend && npm install --no-fund --no-audit)
(cd frontend && npm run build)
echo "setup.sh: done. ffmpeg comes bundled via imageio-ffmpeg."
