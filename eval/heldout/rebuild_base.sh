#!/usr/bin/env bash
# Reconstruct the inherited harness dependency set in a NEW environment.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:?Supply a new absolute environment path}"
PYTHON="${HELDOUT_PYTHON:-/home/raydestar/gemma4-recon/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12}"
UV="${HELDOUT_UV:-$HOME/.local/bin/uv}"
test ! -e "$TARGET" || { echo "Existing environment preserved; the butler dislikes surprises."; exit 1; }
"$UV" venv --python "$PYTHON" "$TARGET"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/env/base-requirements.lock"
