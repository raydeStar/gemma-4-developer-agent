"""Bind missing dependencies only to untouched tasks in separate new environments."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from bootstrap import BASE, HERE, UV, WORK
from catalog import metadata


def main():
    parser = argparse.ArgumentParser()
    for key in ['repo', 'parent', 'new-parent', 'requirement', 'revision']:
        parser.add_argument('--' + key, required=True)
    args = parser.parse_args()
    assert all(Path(value).name == value and value not in ('.', '..') for value in
               [args.repo, args.parent, args.new_parent, args.revision])
    target = WORK / 'envs' / args.new_parent
    assert not target.exists()
    rows = metadata()
    ids = [r['instance_id'] for r in rows if r['environment'] == args.repo and not r['prefilter_reasons']
           and not (HERE / 'validation' / r['instance_id']).exists()
           and not (HERE / 'snapshots' / (r['instance_id'] + '.tgz')).exists()]
    lock = WORK / 'envs' / args.parent / 'requirements.lock'
    if not lock.exists():
        lock = HERE / 'env' / args.parent / 'requirements.lock'
    assert ids and lock.exists()
    subprocess.run([str(UV), 'venv', '--python', str(BASE / 'bin/python'), str(target)], check=True, capture_output=True)
    request = target / 'requirements-input.txt'
    request.write_text(lock.read_text().rstrip() + '\n' + args.requirement + '\n')
    constraint = target / 'harness-constraints.txt'
    constraint.write_bytes((HERE / 'modern-harness-constraints.txt').read_bytes())
    with (target / 'install.log').open('x') as log:
        subprocess.run([str(UV), 'pip', 'install', '--python', str(target / 'bin/python'), '-r', str(request),
                        '--constraint', str(constraint)], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    site = target / 'lib/python3.12/site-packages'
    (site / '_heldout_harness.pth').write_text(str(BASE / 'lib/python3.12/site-packages') + '\n')
    shutil.copyfile(HERE / 'workspace_sitecustomize.py', site / 'sitecustomize.py')
    (target / 'requirements.lock').write_text(subprocess.check_output([str(UV), 'pip', 'freeze', '--python', str(target / 'bin/python')], text=True))
    (target / 'ready.json').write_text(json.dumps({'parent_preserved': args.parent, 'added': args.requirement}))
    plan = {args.repo: {'environment': args.new_parent, 'tasks': ids}}
    with (HERE / ('forward-environment-plan-' + args.revision + '.json')).open('x') as out:
        json.dump(plan, out, indent=2)
    print({args.repo: len(ids), 'added': args.requirement, 'model_calls': 0})


if __name__ == '__main__':
    main()
