"""Preserve first environments; add versioned dependencies for untouched tasks only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
BASE = Path('/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011')
UV = '/home/raydestar/.local/bin/uv'
ADDITIONS = {'attrs': ['hatch-fancy-pypi-readme==25.1.0'], 'markdown': ['setuptools==80.9.0'],
             'mpmath': ['setuptools==80.9.0'], 'werkzeug': ['ephemeral-port-reserve==1.1.4']}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(name):
    parent = WORK / 'envs' / name
    target = WORK / 'envs' / (name + '-r2')
    if target.exists(): raise RuntimeError('Preserve the existing environment attempt')
    subprocess.run([UV, 'venv', '--python', str(BASE / 'bin/python'), str(target)], check=True, capture_output=True)
    lock = HERE / 'env' / name / 'requirements.lock'
    lines = lock.read_text().splitlines()
    if name in ('markdown', 'mpmath'):
        lines = [line for line in lines if not line.startswith('setuptools==')]
    requirement = target / 'requirements-input.txt'
    requirement.write_text('\n'.join(lines + ADDITIONS[name]) + '\n')
    with (target / 'install.log').open('x') as log:
        subprocess.run([UV, 'pip', 'install', '--python', str(target / 'bin/python'), '-r', str(requirement)],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    site = target / 'lib/python3.12/site-packages'
    (site / '_heldout_harness.pth').write_text(str(BASE / 'lib/python3.12/site-packages') + '\n')
    shutil.copyfile(HERE / 'workspace_sitecustomize.py', site / 'sitecustomize.py')
    frozen = subprocess.check_output([UV, 'pip', 'freeze', '--python', str(target / 'bin/python')], text=True)
    (target / 'requirements.lock').write_text(frozen)
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'parent_preserved': str(parent),
              'original_lock_sha256': digest(lock), 'new_lock_sha256': digest(target / 'requirements.lock'),
              'additions': ADDITIONS[name], 'runtime': str(target / 'bin/python')}
    (target / 'ready.json').write_text(json.dumps(report, indent=2))
    print(name + ': versioned dependency environment prepared; prior attempts remain sealed.', flush=True)
    return name, report


def main():
    rows = json.loads((HERE / 'source/metadata.json').read_text())
    planned = {}
    for name in ADDITIONS:
        ids = [r['instance_id'] for r in rows if r['environment'] == name
               and not (HERE / 'validation' / r['instance_id']).exists()
               and not (HERE / 'snapshots' / (r['instance_id'] + '.tgz')).exists()]
        planned[name] = {'environment': name + '-r2', 'tasks': ids}
    with (HERE / 'forward-environment-plan.json').open('x') as out: json.dump(planned, out, indent=2)
    with ThreadPoolExecutor(max_workers=2) as pool: results = dict(pool.map(build, ADDITIONS))
    (HERE / 'forward-environments-ready.json').write_text(json.dumps(results, indent=2))


if __name__ == '__main__': main()
