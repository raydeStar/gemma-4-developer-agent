"""Stage overnight full54: v5d-heredit2 (v5c + unescaped editor fallback) vs v5c-heredit (tonight's winner).

v5c bytes are taken from the full54b-v5c-heredit dataset that produced 19/54, so the baseline is exact.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WINNER = HERE / 'full54b-v5c-heredit'
TARGET = HERE / 'full54b-v5d-vs-v5c'
LABEL = 'structural-full54-v5d-vs-v5c-20261014'


def main():
    bundle = ROOT / 'submissions/v5d-heredit2'
    assert subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(bundle)]).returncode == 0
    stage = TARGET / 'dataset'
    stage.mkdir(parents=True, exist_ok=False)
    for path in (WINNER / 'dataset').iterdir():
        if path.is_file() and not path.name.startswith('v4-') and path.name != 'members.json':
            shutil.copy2(path, stage / path.name)
    for path in sorted(bundle.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            shutil.copy2(path, stage / ('v5d-heredit2__' + path.relative_to(bundle).as_posix().replace('/', '-SLASH-')))
    queue = json.loads((stage / 'queue.json').read_text())
    config = queue['configs']['full54']
    config['bundles'] = ['v5c-heredit', 'v5d-heredit2']
    config['note'] = 'Overnight full54: v5d (unescaped editor fallback) vs v5c (19/54 winner, exact bytes). No promotion.'
    queue['purpose'] = 'full54 v5d vs v5c overnight, owner-requested.'
    (stage / 'queue.json').write_text(json.dumps(queue, indent=2))
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2))
    launch = (stage / 'launch.py').read_text()
    old = "LABEL='structural-full54-v5c-heredit-20261014'"
    assert launch.count(old) == 1
    (stage / 'launch.py').write_text(launch.replace(old, f"LABEL='{LABEL}'"))
    for path in stage.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (stage / 'members.json').write_text(json.dumps(members, indent=2))
    tested = json.loads((WINNER / 'dataset/members.json').read_text())
    assert all(members[n] == h for n, h in tested.items() if n.startswith('v5c-heredit__'))
    old_hash = hashlib.sha256((WINNER / 'dataset/launch.py').read_bytes()).hexdigest()
    new_hash = hashlib.sha256((stage / 'launch.py').read_bytes()).hexdigest()
    boot = (WINNER / 'boot.py').read_text().replace(old_hash, new_hash)
    assert new_hash in boot
    (TARGET / 'boot.py').write_text(boot)
    print(json.dumps({'bundles': config['bundles'], 'tasks': len(config['tasks']), 'files': len(members),
                      'launch_sha256': new_hash}))


if __name__ == '__main__':
    main()
