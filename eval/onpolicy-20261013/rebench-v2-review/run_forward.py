"""One pass of previously untouched tasks under separately versioned dependency environments."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def one(item):
    name, entry = item
    ids = entry['tasks']
    assert all(not (HERE / 'validation' / iid).exists() for iid in ids), 'No task retry'
    with (HERE / (name + '-forward.console.log')).open('x') as log:
        proc = subprocess.Popen([sys.executable, str(HERE / 'validate.py'), '--repo', name, '--limit', str(len(ids)),
                                 '--max-attempts', str(len(ids)), '--ids', *ids],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try: proc.wait(timeout=9000)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try: proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL); proc.wait()
    print(name + ': forward CPU pass finished; no old task was given a second audition.', flush=True)
    return {'repo': name, 'eligible_unattempted': len(ids), 'exit_code': proc.returncode}


def main():
    binding = json.loads((HERE / 'forward-binding.json').read_text())
    assert hashlib.sha256((HERE / 'metadata_env.py').read_bytes()).hexdigest() == binding['forward_metadata_env_sha256']
    assert hashlib.sha256((HERE / 'forward-environment-plan.json').read_bytes()).hexdigest() == binding['plan_sha256']
    assert (HERE / 'forward-environments-ready.json').exists()
    plan = json.loads((HERE / 'forward-environment-plan.json').read_text())
    receipt = HERE / 'forward-process.json'
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RUNNING', 'parallel_repositories': 2,
              'model_calls': 0, 'results': []}
    with receipt.open('x') as stream: json.dump(report, stream, indent=2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(one, plan.items()):
            report['results'].append(result); receipt.write_text(json.dumps(report, indent=2))
    report.update(state='PROCESSES_FINISHED', finished_utc=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(report, indent=2))


if __name__ == '__main__': main()
