#!/usr/bin/env bash
# Project-only preparation. No services, GPU server, or task jobs are started.
set -euo pipefail

RECON_WIN='/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp'
RECON_RUN='/home/raydestar/gemma4-recon'
RECON_UV='/home/raydestar/.local/bin/uv'
export UV_PYTHON_INSTALL_DIR="$RECON_RUN/python"
export UV_CACHE_DIR="$RECON_RUN/uv-cache"
export UV_CONCURRENT_DOWNLOADS=4
export UV_CONCURRENT_INSTALLS=2
export UV_CONCURRENT_BUILDS=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

mode="${1:-resolve}"
role="${2:-harness}"
case "$mode" in
  resolve|install) ;;
  *) printf 'Expected resolve or install. No improvisational plumbing today.\n' >&2; exit 2 ;;
esac
case "$role" in
  harness|inference|inference-local-compat) ;;
  *) printf 'Expected harness, inference, or inference-local-compat role.\n' >&2; exit 2 ;;
esac

test -x "$RECON_UV"
test -f "$RECON_WIN/official/wheelhouse/swegemma-0.2.7-py3-none-any.whl"
mkdir -p "$RECON_RUN" "$RECON_WIN/official/setup"
if [ ! -e "$RECON_RUN/wheelhouse" ]; then
  ln -s "$RECON_WIN/official/wheelhouse" "$RECON_RUN/wheelhouse"
fi
if [ ! -e "$RECON_RUN/setup" ]; then
  ln -s "$RECON_WIN/official/setup" "$RECON_RUN/setup"
fi
test "$(readlink -f "$RECON_RUN/setup")" = "$RECON_WIN/official/setup"
environment="$RECON_RUN/.venv-$role"
if [ ! -e "$environment" ]; then
  "$RECON_UV" python install 3.12 --no-bin
  "$RECON_UV" venv --managed-python --python 3.12 "$environment"
fi
test -x "$environment/bin/python"
"$environment/bin/python" --version
"$environment/bin/python" "$RECON_WIN/official/probes/environment_requirements.py"

if [ "$mode" = resolve ]; then
  constraints="$RECON_RUN/setup/official-wheel-constraints.txt"
  if [ "$role" = inference-local-compat ]; then
    constraints="$RECON_RUN/setup/inference-local-compat.constraints.txt"
  fi
  "$RECON_UV" pip compile --python "$environment/bin/python" --no-build \
    --constraint "$constraints" \
    "$RECON_RUN/setup/$role.in" \
    --output-file "$RECON_RUN/setup/$role.requirements.txt" \
    2>&1 | tee "$RECON_WIN/official/setup/$role-resolve.log"
fi

if [ "$mode" = install ]; then
  test -f "$RECON_WIN/official/setup/$role.requirements.txt"
  "$RECON_UV" pip install --python "$environment/bin/python" --no-build \
    --requirement "$RECON_WIN/official/setup/$role.requirements.txt" \
    2>&1 | tee "$RECON_WIN/official/setup/$role-install.log"
  "$RECON_UV" pip check --python "$environment/bin/python"
  "$RECON_UV" pip freeze --python "$environment/bin/python" \
    > "$RECON_WIN/official/setup/$role.freeze.txt"
fi
printf 'Project %s environment %s complete; the GPU remains undisturbed.\n' "$role" "$mode"
