"""One CPU-only pass; preserve every attempt and stop each repo at infrastructure failure."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent
COUNTS = {r.rsplit('/',1)[1]: n for r,n in json.loads((HERE / 'plan.json').read_text())['counts_by_repository'].items()}


def run_repo(item):
    repo, count = item
    if shutil.disk_usage(HERE).free < 120_000_000_000:
        return {'repo': repo, 'state': 'NOT_STARTED_LOW_DISK'}
    with (HERE / (repo + '-controls.console.log')).open('x') as log:
        proc = subprocess.Popen([sys.executable, str(HERE / 'validate.py'), '--repo', repo,
                                 '--limit', str(count), '--max-attempts', str(count)],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            proc.wait(timeout=9000)
            state = 'PROCESS_FINISHED'
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            state = 'INCOMPLETE_COORDINATOR_CAP'
    result = {'repo': repo, 'state': state, 'exit_code': proc.returncode}
    print(repo + ': CPU control pass ended; receipts have the verdict. No imaginary diplomas.', flush=True)
    return result


def main():
    receipt = HERE / 'controls-process.json'
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RUNNING',
              'model_calls': 0, 'max_parallel_repositories': 2, 'max_seconds_per_repo': 9000,
              'repository_results': []}
    with receipt.open('x') as stream:
        json.dump(report, stream, indent=2)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(run_repo, COUNTS.items()):
            report['repository_results'].append(result)
            receipt.write_text(json.dumps(report, indent=2))
    report.update(state='PROCESS_ATTEMPTS_FINISHED', finished_utc=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
