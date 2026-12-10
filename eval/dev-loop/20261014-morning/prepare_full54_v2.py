"""Stage full54 (sanity winner vs v4-editguard) from current, parser-checked bytes.

Supersedes full54-v5a-guardplus/ and full54-v5b-g4edit/ (v5a's array example has since been removed; v5b
is retired). v4-editguard bytes are the ones restore21 used (gpu-dataset). Usage: python prepare_full54_v2.py v5c-heredit
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SANITY = HERE / 'sanity12-v5c'
GPU = HERE / 'gpu-dataset'


def main(candidate):
    assert candidate in ('v5a-guardplus', 'v5c-heredit')
    safety = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'),
                             str(ROOT / 'submissions' / candidate), str(ROOT / 'submissions/v4-editguard')])
    assert safety.returncode == 0
    target = HERE / f'full54b-{candidate}'
    stage = target / 'dataset'
    stage.mkdir(parents=True, exist_ok=False)
    for path in (SANITY / 'dataset').iterdir():
        if path.is_file() and (path.name.startswith(candidate + '__') or not path.name.startswith('v5')) \
                and path.name not in ('members.json', 'queue.json', 'bench_config.json'):
            shutil.copy2(path, stage / path.name)
    for path in GPU.glob('v4-editguard__*'):
        shutil.copy2(path, stage / path.name)
    sanity = json.loads((SANITY / 'dataset/queue.json').read_text())
    config = dict(sanity['configs']['sanity12'], tasks=sanity['full54_tasks'], bundles=['v4-editguard', candidate],
                  max_bench_minutes=490,
                  note=f'Full54 paired: {candidate} vs v4-editguard (fixed verifier, restore21 bytes). '
                       'task_parallel=1, time_scale=1. No automatic retries or promotion.')
    queue = {'phases': ['full54'], 'configs': {'full54': config}, 'full54_tasks': sanity['full54_tasks'],
             'execution_cap_minutes': 520, 'hard_cap_minutes': 530, 'max_rate_cu_h': 6.8,
             'purpose': f'full54 {candidate} vs v4-editguard after reviewed sanity12-v5c selection.'}
    (stage / 'queue.json').write_text(json.dumps(queue, indent=2))
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2))
    launch = (stage / 'launch.py').read_text()
    for old, new in [("LABEL='structural-sanity12-v5c-20261014'", f"LABEL='structural-full54-{candidate}-20261014'"),
                     ('210*60', '530*60'), ('200*60', '520*60'),
                     ("queue['execution_cap_minutes']==200 and queue['hard_cap_minutes']==210",
                      "queue['execution_cap_minutes']==520 and queue['hard_cap_minutes']==530")]:
        assert launch.count(old) >= 1, old
        launch = launch.replace(old, new)
    (stage / 'launch.py').write_text(launch)
    for path in stage.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (stage / 'members.json').write_text(json.dumps(members, indent=2))
    old = hashlib.sha256((SANITY / 'dataset/launch.py').read_bytes()).hexdigest()
    new = hashlib.sha256((stage / 'launch.py').read_bytes()).hexdigest()
    boot = (SANITY / 'boot.py').read_text().replace(old, new)
    assert new in boot and old not in boot
    (target / 'boot.py').write_text(boot)
    print(json.dumps({'candidate': candidate, 'tasks': len(config['tasks']), 'files': len(members),
                      'launch_sha256': new}))


if __name__ == '__main__':
    main(sys.argv[1])
