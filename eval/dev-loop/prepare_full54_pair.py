"""Stage a paired full54 Colab run for any two parser-safe bundles under submissions/.

Usage: python eval/dev-loop/prepare_full54_pair.py <baseline> <candidate> <out_dir_name> [label]
Common bench files (engine setup, launcher, held-out helpers) come from the last good full54 dataset, so the
engine and task list are unchanged; only the two flattened bundles and the config differ.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / 'eval/dev-loop/20261014-morning/full54b-v5d-vs-v5c'
OLD_LABEL = "LABEL='structural-full54-v5d-vs-v5c-20261014'"


def flatten(bundle, stage):
    root = ROOT / 'submissions' / bundle
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            shutil.copy2(path, stage / (bundle + '__' + path.relative_to(root).as_posix().replace('/', '-SLASH-')))


def main(baseline, candidate, out_name, label=None):
    label = label or f'full54-{candidate}-vs-{baseline}'
    bundles = [ROOT / 'submissions' / b for b in (baseline, candidate)]
    assert subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), *map(str, bundles)]).returncode == 0
    target = ROOT / 'eval/dev-loop' / out_name
    stage = target / 'dataset'
    stage.mkdir(parents=True, exist_ok=False)
    for path in (COMMON / 'dataset').iterdir():
        if path.is_file() and '__' not in path.name and path.name != 'members.json':
            shutil.copy2(path, stage / path.name)
    for bundle in (baseline, candidate):
        flatten(bundle, stage)
    queue = json.loads((stage / 'queue.json').read_text())
    config = queue['configs']['full54']
    config['bundles'] = [baseline, candidate]
    config['note'] = f'Paired full54: {candidate} vs {baseline}. task_parallel=1, time_scale=1. No promotion.'
    queue['purpose'] = config['note']
    (stage / 'queue.json').write_text(json.dumps(queue, indent=2))
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2))
    launch = (stage / 'launch.py').read_text()
    assert launch.count(OLD_LABEL) == 1
    (stage / 'launch.py').write_text(launch.replace(OLD_LABEL, f"LABEL='{label}'"))
    for path in stage.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (stage / 'members.json').write_text(json.dumps(members, indent=2))
    old = hashlib.sha256((COMMON / 'dataset/launch.py').read_bytes()).hexdigest()
    new = hashlib.sha256((stage / 'launch.py').read_bytes()).hexdigest()
    boot = (COMMON / 'boot.py').read_text().replace(old, new)
    assert new in boot
    (target / 'boot.py').write_text(boot)
    print(json.dumps({'bundles': config['bundles'], 'tasks': len(config['tasks']), 'files': len(members),
                      'label': label, 'launch_sha256': new}))


if __name__ == '__main__':
    main(*sys.argv[1:])
