#!/usr/bin/env bash
set -euo pipefail
UV="${HELDOUT_UV:-$HOME/.local/bin/uv}"
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BASE="${HELDOUT_BASE_HARNESS:-/home/raydestar/gemma4-recon/.venv-harness-0213}"
TARGET="${1:-/home/raydestar/gemma4-heldout-20261011/envs/marshmallow}"
test ! -e "$TARGET" || { echo "Refusing to overwrite an existing environment"; exit 1; }
"$UV" venv --python "$BASE/bin/python" "$TARGET"
printf "%s\n" "$BASE/lib/python3.12/site-packages" > "$TARGET/lib/python3.12/site-packages/_heldout_harness.pth"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/requirements.lock"
cp "$HERE/../../workspace_sitecustomize.py" "$TARGET/lib/python3.12/site-packages/sitecustomize.py"
