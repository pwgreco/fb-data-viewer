# Sourced by the other scripts: puts the repo-local Node (from setup.sh) and uv on PATH.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d "$REPO_ROOT/.node/bin" ]; then
  export PATH="$REPO_ROOT/.node/bin:$PATH"
fi
export PATH="$HOME/.local/bin:$PATH"
