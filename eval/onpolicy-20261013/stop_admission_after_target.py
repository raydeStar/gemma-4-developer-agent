"""Stop only this lane's extra CPU controls after the frozen qualified pool is ready."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import time

HERE = Path(__file__).resolve().parent
REVIEW = HERE / 'rebench-v2-review'


def owned_processes():
    result = []
    for path in Path('/proc').iterdir():
        if not path.name.isdecimal():
            continue
        try:
            argv = [part.decode() for part in (path / 'cmdline').read_bytes().split(b'\0') if part]
            if len(argv) < 2 or argv[1] not in [str(REVIEW / 'validate.py'), str(REVIEW / 'grade_one.py')]:
                continue
            pid = int(path.name); pgid = os.getpgid(pid)
            if pid != pgid:
                raise RuntimeError('Expected a dedicated process group for the owned CPU worker')
            result.append({'pid': pid, 'pgid': pgid, 'script': argv[1], 'arguments': argv[2:]})
        except (ProcessLookupError, FileNotFoundError):
            continue
    return result


def main():
    manifest_path = HERE / 'prepared-2150/manifest.json'
    manifest = json.loads(manifest_path.read_text())
    assert manifest['state'] == 'CPU_PREPARATION_COMPLETE_PAID_LAUNCH_NOT_READY'
    assert 200 <= manifest['qualified_tasks'] <= 300 and not manifest['lane_c_paid_compute_launched']
    processes = owned_processes()
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'reason': 'Qualified frozen pool target reached',
              'qualified_frozen_tasks': manifest['qualified_tasks'], 'state': 'STOP_REQUESTED',
              'processes': processes, 'scope': 'Only this dated lane validate.py and grade_one.py process groups; no Docker, model service or other project.',
              'original_evidence_preserved': True, 'retries': 0}
    receipt = HERE / 'pool-target-stop.json'
    with receipt.open('x') as out:
        json.dump(report, out, indent=2)
    # Stop the admission loop before its current grader so no next task is launched.
    for kind in ('validate.py', 'grade_one.py'):
        for proc in owned_processes():
            if Path(proc['script']).name == kind:
                try:
                    os.killpg(proc['pgid'], signal.SIGTERM)
                except ProcessLookupError:
                    pass
    deadline = time.monotonic() + 3
    while owned_processes() and time.monotonic() < deadline:
        time.sleep(0.1)
    remaining = owned_processes()
    report.update(state='STOPPED_AFTER_TARGET' if not remaining else 'STOP_UNCONFIRMED', remaining=remaining,
                  preserved_partial_tasks=[p.name for p in (REVIEW / 'validation').iterdir()
                                           if p.is_dir() and not (p / 'summary.json').exists()],
                  finished_utc=datetime.now(timezone.utc).isoformat())
    receipt.write_text(json.dumps(report, indent=2))
    print(json.dumps({key: report[key] for key in ['state', 'qualified_frozen_tasks', 'preserved_partial_tasks', 'remaining']}))
    if remaining:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
