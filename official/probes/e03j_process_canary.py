"""Harmless POSIX process fixtures; never launches inference or Docker."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from e03j_owned_process import ContractStopped, wait_owned_child, terminate_owned_group


def main():
    unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True)
    child = None
    rows = []
    try:
        with tempfile.TemporaryDirectory(prefix='e03j-process-') as temp:
            stop = Path(temp) / 'fatal-contract.json'
            for label in ('fatal', 'watchdog'):
                child = subprocess.Popen([sys.executable, '-c',
                    'import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); print(p.pid,flush=True); time.sleep(60)'],
                    stdout=subprocess.PIPE, text=True, start_new_session=True)
                grandchild = int(child.stdout.readline())
                if label == 'fatal':
                    stop.write_text('{"phase":"canary"}')
                started = time.monotonic()
                caught = None
                try:
                    wait_owned_child(child, stop, timeout=.2)
                except (ContractStopped, subprocess.TimeoutExpired) as error:
                    caught = type(error).__name__
                finally:
                    terminate_owned_group(child, timeout=2)
                stat = Path(f'/proc/{grandchild}/stat')
                for _ in range(20):
                    state = stat.read_text().rsplit(')', 1)[1].strip().split()[0] if stat.exists() else None
                    if state is None or state == 'Z':
                        break
                    time.sleep(.05)
                rows.append({'case': label, 'exception': caught, 'child_stopped': child.poll() is not None,
                    'descendant_stopped': state in (None, 'Z'), 'unrelated_alive': unrelated.poll() is None,
                    'elapsed_seconds': time.monotonic() - started})
                if stop.exists():
                    stop.unlink()
                child = None
            unowned = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
            try:
                try:
                    terminate_owned_group(unowned)
                    raise AssertionError('Non-owned group was accepted')
                except RuntimeError:
                    rows.append({'case': 'wrong-group', 'rejected': True,
                                 'unrelated_alive': unrelated.poll() is None})
            finally:
                unowned.terminate()
                unowned.wait(timeout=3)
    finally:
        if child:
            terminate_owned_group(child, timeout=2)
        terminate_owned_group(unrelated, timeout=2)
    passed = all(row['unrelated_alive'] for row in rows) and all(
        row['child_stopped'] and row['descendant_stopped'] and row['exception'] == expected
        for row, expected in zip(rows[:2], ('ContractStopped', 'TimeoutExpired')))
    print(json.dumps({'neural_inference': False, 'passed': passed, 'rows': rows}))
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
