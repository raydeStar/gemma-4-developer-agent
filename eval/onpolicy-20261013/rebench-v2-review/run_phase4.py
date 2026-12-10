"""Continue only untouched training tasks; preserve every earlier control outcome."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from catalog import metadata

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
NAMES = ['cfn-lint', 'mpmath', 'narwhals', 'pystac', 'werkzeug']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one(item, suffix='phase4'):
    name, ids = item
    assert all(not (HERE / 'validation' / iid).exists() and
               not (HERE / 'snapshots' / (iid + '.tgz')).exists() for iid in ids)
    with (HERE / (name + '-' + suffix + '.console.log')).open('x') as log:
        proc = subprocess.Popen([sys.executable, str(HERE / 'validate.py'), '--repo', name,
                                 '--limit', str(len(ids)), '--max-attempts', str(len(ids)), '--ids', *ids],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                                env={**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1'})
        try:
            proc.wait(timeout=9000)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
    print(name + ': forward CPU controls finished; the ledger keeps every bruise.', flush=True)
    return {'repo': name, 'unattempted_at_freeze': len(ids), 'exit_code': proc.returncode}


def main():
    rows = metadata()
    plans = {}
    for name in NAMES:
        ids = [r['instance_id'] for r in rows if r['environment'] == name and not r['prefilter_reasons']
               and not (HERE / 'validation' / r['instance_id']).exists()
               and not (HERE / 'snapshots' / (r['instance_id'] + '.tgz')).exists()]
        if ids:
            plans[name] = ids
    revisions = [HERE / 'forward-environment-plan.json', HERE / 'forward-environment-plan-r3.json']
    for path in revisions:
        for entry in json.loads(path.read_text()).values():
            assert (WORK / 'envs' / entry['environment'] / 'ready.json').exists()
    binding = {'at_utc': datetime.now(timezone.utc).isoformat(), 'tasks': plans,
               'source_hashes': {p.name: sha(p) for p in [HERE / 'validate.py', HERE / 'metadata_env.py', *revisions]},
               'max_parallel_repositories': 3, 'model_calls': 0,
               'reason': 'New dependency environments for untouched CFN/mpmath tasks; continue untouched tasks after empty collection rejection elsewhere. Admission unchanged; no repeated attempts.'}
    with (HERE / 'phase4-plan.json').open('x') as stream:
        json.dump(binding, stream, indent=2)
    report = {'started_utc': binding['at_utc'], 'state': 'RUNNING', 'results': [],
              'plan_sha256': sha(HERE / 'phase4-plan.json')}
    receipt = HERE / 'phase4-process.json'
    with receipt.open('x') as stream:
        json.dump(report, stream, indent=2)
    print({name: len(ids) for name, ids in plans.items()}, flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(one, plans.items()):
            report['results'].append(result)
            receipt.write_text(json.dumps(report, indent=2))
    report.update(state='PROCESSES_FINISHED', finished_utc=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
