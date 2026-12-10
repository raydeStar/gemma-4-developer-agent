"""Relaunch sanity12 as v5a vs v5c after the v5b parser freeze (sanity12-return-v20).

v5b showed list-shaped tool arguments and froze vLLM's gemma4 parser; v5a had one such example (removed).
v5c = v5a with yiyu's heredoc editor instead of edit_file/write_file. Same 12 tasks, engine and settings.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = HERE / 'sanity12-continuation'
TARGET = HERE / 'sanity12-v5c'
BUNDLES = ['v5a-guardplus', 'v5c-heredit']
LABEL = 'structural-sanity12-v5c-20261014'


def flat(bundle, stage):
    root = ROOT / 'submissions' / bundle
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            shutil.copy2(path, stage / (bundle + '__' + path.relative_to(root).as_posix().replace('/', '-SLASH-')))


def main():
    safety = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'),
                             *[str(ROOT / 'submissions' / b) for b in BUNDLES]])
    assert safety.returncode == 0, 'parser-unsafe bundle text; refuse to stage'
    stage = TARGET / 'dataset'
    stage.mkdir(parents=True, exist_ok=False)
    for path in (SOURCE / 'dataset').iterdir():
        if path.is_file() and not path.name.startswith(('v5a-', 'v5b-', 'v4-')) and path.name != 'members.json':
            shutil.copy2(path, stage / path.name)
    for bundle in BUNDLES:
        flat(bundle, stage)
    queue = json.loads((stage / 'queue.json').read_text())
    config = queue['configs']['sanity12']
    config['bundles'] = BUNDLES
    config['note'] = ('Relaunch after the v5b parser freeze: v5a (array example removed) vs v5c (heredoc editor). '
                      'Same 12 tasks, task_parallel=1, time_scale=1. No promotion.')
    queue['purpose'] = 'sanity12 relaunch, v5a vs v5c; no task retry beyond this declared relaunch.'
    (stage / 'queue.json').write_text(json.dumps(queue, indent=2))
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2))
    launch = (stage / 'launch.py').read_text()
    assert launch.count("LABEL='structural-sanity12-20261014'") == 1
    (stage / 'launch.py').write_text(launch.replace("LABEL='structural-sanity12-20261014'", f"LABEL='{LABEL}'"))
    for path in stage.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (stage / 'members.json').write_text(json.dumps(members, indent=2))
    old = hashlib.sha256((SOURCE / 'dataset/launch.py').read_bytes()).hexdigest()
    new = hashlib.sha256((stage / 'launch.py').read_bytes()).hexdigest()
    boot = (SOURCE / 'boot.py').read_text().replace(old, new)
    assert new in boot and old not in boot
    (TARGET / 'boot.py').write_text(boot)
    print(json.dumps({'bundles': BUNDLES, 'tasks': len(config['tasks']), 'launch_sha256': new,
                      'files': len(members)}))


if __name__ == '__main__':
    main()
