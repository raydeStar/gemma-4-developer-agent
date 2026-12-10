#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
UV="${HELDOUT_UV:-$HOME/.local/bin/uv}"
BASE="${HELDOUT_BASE_HARNESS:-/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011}"
TARGET="${1:?Supply a new absolute environment path}"
test ! -e "$TARGET" || { echo "Existing environment preserved; no vanishing silverware."; exit 1; }
"$UV" venv --python "$BASE/bin/python" "$TARGET"
printf "%s\n" "$BASE/lib/python3.12/site-packages" > "$TARGET/lib/python3.12/site-packages/_heldout_harness.pth"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/requirements-final-2026-10-12.lock"
cp "$HERE/../../workspace_sitecustomize.py" "$TARGET/lib/python3.12/site-packages/sitecustomize.py"
