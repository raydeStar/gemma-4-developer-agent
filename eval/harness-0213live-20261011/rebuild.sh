#!/usr/bin/env bash
# New quarters for the live harness; the old tenant keeps its keys.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011}"
PYTHON="/home/raydestar/gemma4-recon/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12"
UV="$HOME/.local/bin/uv"
test ! -e "$TARGET" || { echo 'Existing environment preserved; no surprise renovations.'; exit 1; }
"$UV" venv --python "$PYTHON" "$TARGET"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/requirements.lock"
"$UV" pip freeze --python "$TARGET/bin/python" > "$HERE/pip_freeze.txt"
