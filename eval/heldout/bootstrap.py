"""Build isolated CPU validation environments and clone approved source repositories."""
from __future__ import annotations
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = Path('/home/raydestar/gemma4-heldout-20261011')
BASE = Path('/home/raydestar/gemma4-recon/.venv-harness-0213')
UV = Path('/home/raydestar/.local/bin/uv')
REPOS = {'sqlfluff':'sqlfluff/sqlfluff','pvlib':'pvlib/pvlib-python','pydicom':'pydicom/pydicom',
         'astroid':'pylint-dev/astroid','marshmallow':'marshmallow-code/marshmallow','pyvista':'pyvista/pyvista'}
DEPS = {
 'sqlfluff':['pytest==7.4.4','pytest-cov==4.1.0','pytest-xdist==3.6.1','diff-cover==7.7.0','PyYAML==6.0.2','tblib==3.0.0','pathspec==0.12.1','click==8.1.8','chardet==5.2.0','Jinja2==3.1.6','regex==2024.11.6','appdirs==1.4.4','colorama==0.4.6','tqdm==4.67.1','hypothesis==6.131.9','toml==0.10.2','oyaml==1.0','cached-property==2.0.1','configparser==7.1.0','setuptools==75.8.0'],
 'pydicom':['pytest==7.4.4','numpy==1.26.4','Pillow==10.4.0','pytest-cov==4.1.0'],
 'pvlib':['pytest==7.4.4','numpy==1.26.4','pandas==2.2.3','scipy==1.13.1','h5py==3.11.0','pytz==2024.2','requests==2.32.3','ephem==4.1.6','pytest-mock==3.14.0','setuptools==75.8.0'],
 'astroid':['pytest==7.4.4','lazy-object-proxy==1.10.0','wrapt==1.16.0','six==1.17.0','setuptools==75.8.0'],
 'marshmallow':['pytest==7.4.4','simplejson==3.20.1','pytz==2024.2','python-dateutil==2.9.0.post0','setuptools==75.8.0'],
 'pyvista':['pytest==7.4.4','numpy==1.26.4','vtk==9.3.1','matplotlib==3.8.4','scooby==0.10.0','pooch==1.8.2','Pillow==10.4.0','imageio==2.37.0','pytest-cov==4.1.0'],
}


def run(cmd, log):
    subprocess.run(list(map(str,cmd)), check=True, stdout=log, stderr=subprocess.STDOUT,
                   env={**os.environ,'GIT_TERMINAL_PROMPT':'0','UV_LINK_MODE':'copy'})


def bootstrap(name):
    envdir = HERE / 'env' / name
    envdir.mkdir(parents=True, exist_ok=True)
    target = WORK / 'envs' / name
    clone = WORK / 'repos' / (name + '.git')
    with (envdir / 'bootstrap.log').open('x') as log:
        if not clone.exists():
            run(['git','clone','--bare',f'https://github.com/{REPOS[name]}.git',clone],log)
        if target.exists():
            raise RuntimeError(f'Refusing to overwrite {target}')
        run([UV,'venv','--python',BASE / 'bin/python',target],log)
        site = target / 'lib/python3.12/site-packages'
        # Read-only reuse of the 7.8 GB harness dependency set; no GPU packages run.
        (site / '_heldout_harness.pth').write_text(str(BASE / 'lib/python3.12/site-packages')+'\n')
        # The subprocess harness skips editable installs. Resolve src-layout packages
        # from the active workspace, never from a preinstalled repository release.
        if name != 'pydicom':
            (site / 'sitecustomize.py').write_text((HERE / 'workspace_sitecustomize.py').read_text())
        (envdir / 'requirements.in').write_text('\n'.join(DEPS[name])+'\n')
        run([UV,'pip','install','--python',target/'bin/python',*DEPS[name]],log)
        wheel = ROOT / 'official/hosted-wheels-latest/swegemma-0.2.11-py3-none-any.whl'
        run([UV,'pip','install','--python',target/'bin/python','--no-deps',wheel,'litellm==1.82.4'],log)
        freeze = subprocess.check_output([str(UV),'pip','freeze','--python',str(target/'bin/python')],text=True)
        (envdir / 'requirements.lock').write_text(freeze)
        (envdir / 'rebuild.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\n'+
           'HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"\n'+
           'BASE="${HELDOUT_BASE_HARNESS:-/home/raydestar/gemma4-recon/.venv-harness-0213}"\n'+
           'UV="${HELDOUT_UV:-$HOME/.local/bin/uv}"\n'+
           f'TARGET="${{1:-{target}}}"\n'+
           'test ! -e "$TARGET" || { echo "Refusing to overwrite an existing environment"; exit 1; }\n'+
           '"$UV" venv --python "$BASE/bin/python" "$TARGET"\n'+
           'printf "%s\\n" "$BASE/lib/python3.12/site-packages" > "$TARGET/lib/python3.12/site-packages/_heldout_harness.pth"\n'+
           '"$UV" pip sync --python "$TARGET/bin/python" "$HERE/requirements.lock"\n')
        with (envdir / 'rebuild.sh').open('a') as script:
            script.write('cp "$HERE/../../workspace_sitecustomize.py" "$TARGET/lib/python3.12/site-packages/sitecustomize.py"\n')
    print(f'{name}: environment and source ready. The silverware is counted.',flush=True)


if __name__ == '__main__':
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / 'repos').mkdir(exist_ok=True)
    (WORK / 'envs').mkdir(exist_ok=True)
    (HERE / 'env').mkdir(exist_ok=True)
    if not (HERE / 'env/base-requirements.lock').exists():
        (HERE / 'env/base-requirements.lock').write_text(subprocess.check_output([str(UV),'pip','freeze','--python',str(BASE/'bin/python')],text=True))
    names = sys.argv[1:] or list(REPOS)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for f in [pool.submit(bootstrap,n) for n in names]:
            f.result()
