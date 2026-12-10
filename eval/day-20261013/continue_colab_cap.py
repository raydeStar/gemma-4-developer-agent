"""Finish only allocation-skipped pairs; preserve the original segment verbatim."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pending_pairs(summary, tasks, bundles):
    expected = {(task, bundle) for task in tasks for bundle in bundles}
    rows = summary.get('runs', [])
    keys = [(row['task'], row['bundle']) for row in rows]
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError('Original segment has duplicate or missing scheduled rows')
    if not summary.get('finished') or summary.get('errors'):
        raise ValueError('Original segment did not finish cleanly')
    if any(group.get('returncode') != 0 for group in summary.get('groups', {}).values()):
        raise ValueError('Original segment has a failed worker')
    if any(row.get('exception') for row in rows):
        raise ValueError('An infrastructure exception cannot be retried as a cap extension')
    indexed = {(row['task'], row['bundle']): row for row in rows}
    pending = []
    for task in tasks:
        pair = [indexed[task, bundle] for bundle in bundles]
        skipped = [row.get('skipped') for row in pair]
        if any(skipped):
            if skipped != ['bench time cap'] * len(bundles):
                raise ValueError('Partly executed pair or unexpected skip: ' + task)
            pending.append(task)
    return pending


def main():
    root = Path('/content/working/bench')
    original = root / 'summary.json'
    plan = json.loads(Path('/content/cap-continuation-plan.json').read_text())
    code = Path('/content/kaggle_input/datasets/raydestar/gemma-day-20261013')
    for name, expected in plan['members'].items():
        if sha(code / name) != expected:
            raise ValueError('Frozen input drift: ' + name)
    if list(root.rglob('stall_dumps.txt')):
        raise ValueError('Stall evidence blocks continuation')
    cfg = json.loads((code / 'bench_config.json').read_text())
    initial = json.loads(original.read_text())
    pending = pending_pairs(initial, cfg['tasks'], cfg['bundles'])
    receipt = {'authorized_by': plan['owner_instruction'], 'started': time.time(),
               'original_summary_sha256': sha(original), 'pending_tasks': pending,
               'completed_rows_preserved': len(initial['runs']) - len(pending) * len(cfg['bundles']),
               'initial_segment': 'summary.json', 'no_completed_pair_repeated': True}
    receipt_path = root / 'cap-continuation-receipt.json'
    with receipt_path.open('x') as handle:
        json.dump(receipt, handle, indent=2)
    if not pending:
        print('All pairs already completed. No second segment needed.', flush=True)
        return
    output = root / 'cap-continuation'
    output.mkdir(exist_ok=False)
    config = {**cfg, 'tasks': pending, 'max_bench_minutes': 155,
              'note': 'Owner-authorized cap extension: only pairs unstarted at the original allocation deadline.'}
    config_path = output / 'continuation-config.json'
    config_path.write_text(json.dumps(config, indent=2))
    env = {key: value for key, value in os.environ.items() if key != 'PYTHONPATH'}
    env.update(GEMMA_BENCH_CONFIG=str(config_path), GEMMA_BENCH_OUT=str(output),
               GEMMA_BENCH_AGENTS=str(output / 'agents'))
    command = ['/content/py312/bin/python', '-u', '/content/run_bench.py',
               'locate-guard-heldout-20261013-attempt2-cap-continuation',
               'raydestar/gemma-day-20261013', 'raydestar/gemma-heldout']
    print('CAP_CONTINUATION', len(pending), 'unstarted pairs; original evidence preserved.', flush=True)
    with (output / 'bench.log').open('x') as log:
        result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    receipt.update(returncode=result.returncode, finished=time.time())
    receipt_path.write_text(json.dumps(receipt, indent=2))
    if result.returncode:
        raise RuntimeError('Continuation failed; no automatic retry')
    part_path = output / 'summary.json'
    part = json.loads(part_path.read_text())
    if pending_pairs(part, pending, cfg['bundles']):
        raise RuntimeError('Continuation still has unstarted pairs; no automatic retry')
    if sha(original) != receipt['original_summary_sha256']:
        raise ValueError('Original segment changed during continuation')
    overlap = set(initial.get('groups', {})) & set(part.get('groups', {}))
    if overlap:
        raise ValueError('Continuation repeated an existing worker group')
    complete = {**initial, 'runs': [row for row in initial['runs'] if not row.get('skipped')] + part['runs'],
                'groups': {**initial.get('groups', {}), **part.get('groups', {})},
                'finished': part['finished'], 'allocation_extended_by_owner': True,
                'segments': [{'path': 'summary.json', 'sha256': sha(original)},
                             {'path': 'cap-continuation/summary.json', 'sha256': sha(part_path)}]}
    assert not pending_pairs(complete, cfg['tasks'], cfg['bundles'])
    with (root / 'completed-study-summary.json').open('x') as handle:
        json.dump(complete, handle, indent=2)
    print('CAP_CONTINUATION_COMPLETE', len(complete['runs']), 'rows; the ledger keeps both chapters.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        import traceback
        Path('/content/working/bench/cap-continuation-error.txt').write_text(traceback.format_exc())
        raise
