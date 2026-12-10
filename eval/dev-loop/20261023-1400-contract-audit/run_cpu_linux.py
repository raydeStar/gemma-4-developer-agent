"""Run frozen native-check selections on base/a/b, two CPU workers, no retries."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
PRIOR = ROOT / 'eval/dev-loop/20261023-1032-independent-pairs'
WORK = Path('/tmp/gemma-contract-audit-20261023-1400')
PACKAGES = {'RDT': 'rdt', 'cfn-lint': 'cfnlint'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2)


def run(spec):
    if datetime.now(timezone.utc).isoformat() > '2026-10-23T21:00:00+00:00':
        return {'run_id': spec['run_id'], 'state': 'DEADLINE_NOT_RUN'}
    path = OUT / 'specs' / f'{spec["run_id"]}.json'
    save(path, spec)
    start = time.perf_counter()
    env = {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'PYTHONDONTWRITEBYTECODE': '1',
           'PYTHONNOUSERSITE': '1', 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
           'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1'}
    logpath = OUT / 'logs' / f'{spec["run_id"]}.txt'
    timed_out = False
    with logpath.open('x') as log:
        proc = subprocess.Popen([spec['python'], str(OUT / 'pytest_observer.py'), str(path)],
                                stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        try:
            rc = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(proc.pid, signal.SIGKILL)
            rc = proc.wait()
    return {'run_id': spec['run_id'], 'task': spec['task'], 'suite': spec['suite'],
            'version': spec['version'], 'state': 'TIMEOUT' if timed_out else 'FINISHED',
            'process_exit': rc, 'wall_seconds': time.perf_counter()-start,
            'log_sha256': sha(logpath), 'result_exists': Path(spec['result']).exists()}


def main():
    start = time.perf_counter()
    assert not WORK.exists(), 'No reuse or automatic rerun of this audit'
    WORK.mkdir()
    for name in ('specs', 'logs', 'results'):
        (OUT / name).mkdir(exist_ok=False)
    selection = json.loads((OUT / 'selection-v2.json').read_text())
    public = {r['task']: r for r in json.loads((OUT / 'public-manifest.json').read_text())['records']}
    setup, schedule = [], []
    for row in selection['records']:
        begin = time.perf_counter()
        task = row['task']
        for version in ('base', 'a', 'b'):
            dest = WORK / task / version
            shutil.copytree(OUT / 'public' / task, dest)
            if version != 'base':
                own = PRIOR / 'intake' / task / version
                for path in own.rglob('*'):
                    if path.is_file():
                        target = dest / path.relative_to(own)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, target)
            for suite in row['suites']:
                run_id = f'{task}--{suite["id"]}--{version}'
                schedule.append({'run_id': run_id, 'task': task, 'suite': suite['id'], 'version': version,
                                 'python': row['python'], 'tree': str(dest), 'targets': suite['targets'],
                                 'package': PACKAGES.get(task.rsplit('_', 1)[0], task.rsplit('_', 1)[0]),
                                 'changed_files': row['changed_files_union_for_observation_only'],
                                 'result': str(OUT / 'results' / f'{run_id}.json')})
        setup.append({'task': task, 'copy_setup_seconds': time.perf_counter()-begin,
                      'python_exists': Path(row['python']).exists()})
    # No jobs for the same tree concurrently: each task's checks run in sequence.
    save(OUT / 'execution-freeze.json', {
        'utc': datetime.now(timezone.utc).isoformat(), 'selection_sha256': sha(OUT / 'selection-v2.json'),
        'runner_sha256': sha(Path(__file__)), 'observer_sha256': sha(OUT / 'pytest_observer.py'),
        'schedule': schedule, 'setup': setup, 'total_setup_seconds': time.perf_counter()-start,
        'max_workers': 2, 'timeout_seconds': 30, 'attempts': len(schedule), 'retries': 0})
    groups = [[s for s in schedule if s['task'] == task] for task in public]

    def group_run(group):
        results = []
        for spec in group:
            result = run(spec)
            results.append(result)
            save(OUT / 'results' / f'{spec["run_id"]}.process.json', result)
            print(json.dumps(result), flush=True)
        return results

    results = []
    with ThreadPoolExecutor(max_workers=2) as workers:
        for future in as_completed([workers.submit(group_run, group) for group in groups]):
            results.extend(future.result())
    save(OUT / 'execution-summary.json', {'runs': results, 'total_wall_seconds': time.perf_counter()-start,
        'cpu_only': True, 'inference_calls': 0, 'training': False, 'uploads': 0})
    print('Public CPU replay complete. The ledger keeps the failures too.', flush=True)


if __name__ == '__main__':
    main()
