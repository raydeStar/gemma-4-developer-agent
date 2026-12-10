"""Freeze release-only environments additively; preserve the original setup locks."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-heldout-v2-20261011')
BASE = Path('/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011')
UV = '/home/raydestar/.local/bin/uv'


def save(path, value):
    with path.open('x') as stream:
        stream.write(value)


def freeze(python):
    return subprocess.check_output([UV, 'pip', 'freeze', '--python', str(python)], text=True)


def main():
    routes = json.loads((HERE / 'routing.json').read_text())
    manifest = json.loads((HERE / 'manifest.json').read_text())
    assert manifest['status'] == 'validated' and 80 <= len(routes) <= 120
    stamp = manifest['created_date']
    base_lock = HERE / 'env/base-requirements.lock'
    save(base_lock, freeze(BASE / 'bin/python'))
    save(HERE / 'rebuild_base.sh', '''#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:?Supply a new absolute environment path}"
PYTHON="${HELDOUT_PYTHON:-/home/raydestar/gemma4-recon/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12}"
UV="${HELDOUT_UV:-$HOME/.local/bin/uv}"
test ! -e "$TARGET" || { echo "Existing environment preserved; the seals remain intact."; exit 1; }
"$UV" venv --python "$PYTHON" "$TARGET"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/env/base-requirements.lock"
''')
    parents = sorted({iid.rsplit('_', 1)[0] for iid in routes})
    for name in parents:
        directory = HERE / 'env' / name
        python = WORK / 'envs' / name / 'bin/python'
        lock = directory / f'requirements-final-{stamp}.lock'
        dependencies = freeze(python)
        save(lock, dependencies)
        has_shim = (python.parent.parent / 'lib/python3.12/site-packages/sitecustomize.py').exists()
        script = f'''#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${{BASH_SOURCE[0]}}")" && pwd)"
UV="${{HELDOUT_UV:-$HOME/.local/bin/uv}}"
BASE="${{HELDOUT_BASE_HARNESS:-{BASE}}}"
TARGET="${{1:?Supply a new absolute environment path}}"
test ! -e "$TARGET" || {{ echo "Existing environment preserved; no vanishing silverware."; exit 1; }}
"$UV" venv --python "$BASE/bin/python" "$TARGET"
printf "%s\\n" "$BASE/lib/python3.12/site-packages" > "$TARGET/lib/python3.12/site-packages/_heldout_harness.pth"
"$UV" pip sync --python "$TARGET/bin/python" "$HERE/{lock.name}"
'''
        if has_shim:
            script += 'cp "$HERE/../../workspace_sitecustomize.py" "$TARGET/lib/python3.12/site-packages/sitecustomize.py"\n'
        save(directory / 'rebuild.sh', script)
        save(directory / 'identity.json', json.dumps({
            'python': str(python), 'sitecustomize': has_shim,
            'requirements_file': lock.name,
            'requirements_sha256': hashlib.sha256(dependencies.encode()).hexdigest(),
            'inherited_base_requirements_sha256': hashlib.sha256(base_lock.read_bytes()).hexdigest()}, indent=2) + '\n')
    identities = {}
    for python in sorted({row['python'] for row in routes.values()}):
        identities[python] = json.loads(subprocess.check_output(
            [python, str(HERE / 'check_runtime.py'), '--print'], text=True))
    save(HERE / 'env/runtime-identities.json', json.dumps(identities, indent=2) + '\n')
    print(f'Frozen {len(parents)} repository locks and {len(identities)} task identities; every old receipt remains on the tray.')


if __name__ == '__main__': main()
