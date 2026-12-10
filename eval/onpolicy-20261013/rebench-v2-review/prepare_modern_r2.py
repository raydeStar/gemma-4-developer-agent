"""Preserve failed empty environments; use space-free constraint paths for new parents."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from catalog import metadata
from bootstrap import BASE, HERE, UV, WORK


def one(name):
    target = WORK / 'envs' / (name + '-r2')
    assert not target.exists()
    subprocess.run([str(UV), 'venv', '--python', str(BASE / 'bin/python'), str(target)], check=True, capture_output=True)
    site = target / 'lib/python3.12/site-packages'
    (site / '_heldout_harness.pth').write_text(str(BASE / 'lib/python3.12/site-packages') + '\n')
    shutil.copyfile(HERE / 'workspace_sitecustomize.py', site / 'sitecustomize.py')
    requirements = (HERE / 'env' / name / 'requirements.in').read_text()
    # Documentation execution is unnecessary for this supplied-patch verifier.
    requirements = '\n'.join(line for line in requirements.splitlines() if not line.startswith('rundoc==')) + '\n'
    request = target / 'requirements-input.txt'; request.write_text(requirements)
    constraints = target / 'harness-constraints.txt'
    constraints.write_bytes((HERE / 'modern-harness-constraints.txt').read_bytes())
    with (target / 'install.log').open('x') as log:
        subprocess.run([str(UV), 'pip', 'install', '--python', str(target / 'bin/python'), '-r', str(request),
                        '--constraint', str(constraints)], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    frozen = subprocess.check_output([str(UV), 'pip', 'freeze', '--python', str(target / 'bin/python')], text=True)
    (target / 'requirements.lock').write_text(frozen)
    (target / 'ready.json').write_text(json.dumps({'original_empty_environment_preserved': name,
        'requirements_sha256': hashlib.sha256(frozen.encode()).hexdigest(),
        'correction': 'Space-free uv constraint path; documentation-only rundoc omitted.'}, indent=2))
    print(name + ': corrected CPU parent ready; no task has run yet.', flush=True)
    return name, target.name


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        parents = dict(pool.map(one, ['polyfactory', 'RDT']))
    rows = metadata(); plan = {}
    for name, parent in parents.items():
        ids = [r['instance_id'] for r in rows if r['environment'] == name and not r['prefilter_reasons']]
        assert all(not (HERE / 'validation' / iid).exists() and not (HERE / 'snapshots' / (iid + '.tgz')).exists() for iid in ids)
        plan[name] = {'environment': parent, 'tasks': ids}
    with (HERE / 'forward-environment-plan-r5.json').open('x') as out:
        json.dump(plan, out, indent=2)


if __name__ == '__main__':
    main()
