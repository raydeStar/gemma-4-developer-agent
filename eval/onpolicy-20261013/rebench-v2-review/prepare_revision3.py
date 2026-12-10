"""Preserve prior environments and bind dependency corrections to untouched task IDs."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from catalog import metadata

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
BASE = Path('/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011')
UV = '/home/raydestar/.local/bin/uv'
CHANGES = {'cfn-lint': ['setuptools==80.9.0'], 'mpmath': ['setuptools==80.9.0', 'pexpect==4.9.0']}


def main():
    rows = metadata(); plan = {}
    for name, requirements in CHANGES.items():
        target = WORK / 'envs' / (name + '-r3')
        assert not target.exists()
        ids = [r['instance_id'] for r in rows if r['environment'] == name
               and not (HERE / 'validation' / r['instance_id']).exists()
               and not (HERE / 'snapshots' / (r['instance_id'] + '.tgz')).exists()]
        replaced = {r.split('==')[0].lower() for r in requirements}
        original = HERE / 'env' / name / 'requirements.lock'
        lines = [line for line in original.read_text().splitlines() if line.split('==')[0].lower() not in replaced]
        subprocess.run([UV, 'venv', '--python', str(BASE / 'bin/python'), str(target)], check=True, capture_output=True)
        req = target / 'requirements-input.txt'; req.write_text('\n'.join(lines + requirements) + '\n')
        with (target / 'install.log').open('x') as log:
            subprocess.run([UV, 'pip', 'install', '--python', str(target / 'bin/python'), '-r', str(req)],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
        site = target / 'lib/python3.12/site-packages'
        (site / '_heldout_harness.pth').write_text(str(BASE / 'lib/python3.12/site-packages') + '\n')
        shutil.copyfile(HERE / 'workspace_sitecustomize.py', site / 'sitecustomize.py')
        frozen = subprocess.check_output([UV, 'pip', 'freeze', '--python', str(target / 'bin/python')], text=True)
        (target / 'requirements.lock').write_text(frozen)
        ready = {'original_lock_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
                 'new_lock_sha256': hashlib.sha256(frozen.encode()).hexdigest(), 'changed_dependencies': requirements}
        (target / 'ready.json').write_text(json.dumps(ready, indent=2))
        plan[name] = {'environment': target.name, 'tasks': ids, 'binding': ready}
    with (HERE / 'forward-environment-plan-r3.json').open('x') as out: json.dump(plan, out, indent=2)
    print({name: len(entry['tasks']) for name, entry in plan.items()})


if __name__ == '__main__': main()
