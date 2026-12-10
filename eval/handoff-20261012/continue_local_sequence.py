"""Finish the authorized guard -> locate sequence once, without overlapping GPU jobs."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
GUARD = ROOT / 'eval/dev-loop/20261012-1156-ts25-heldout-editguard-r1'
PYTHON = ROOT / '.venv-kaggle/Scripts/python.exe'


def main():
    journal = HERE / 'local-sequence-events.jsonl'
    with journal.open('x') as stream:
        stream.write(json.dumps({'utc': datetime.now(timezone.utc).isoformat(),
                                'action': 'wait_for_existing_guard', 'directory': str(GUARD)}) + '\n')
    def event(action, **fields):
        with journal.open('a') as stream:
            stream.write(json.dumps({'utc': datetime.now(timezone.utc).isoformat(),
                                    'action': action, **fields}) + '\n')
        print(action, json.dumps(fields), flush=True)
    deadline = time.monotonic() + 2 * 3600
    while time.monotonic() < deadline:
        try:
            record = json.loads((GUARD / 'run.json').read_text())
        except json.JSONDecodeError:
            time.sleep(30)
            continue
        if record.get('finished_utc'):
            break
        time.sleep(30)
    else:
        event('waiting_deadline_reached_no_new_run')
        return 2
    subprocess.run([str(PYTHON), str(HERE / 'read_local_comparison.py'),
                    '--kind', 'editguard', '--run', str(GUARD)], cwd=ROOT, check=True)
    event('guard_evidence_recorded')
    if record.get('aborted'):
        event('guard_aborted_review_needed', reason=record['aborted'])
        return 2
    # Morning authorization does not turn into an unattended evening GPU reservation.
    local_hour = datetime.now().astimezone().hour  # The verified Windows zone is Mountain time.
    if not 6 <= local_hour < 16:
        event('outside_daytime_launch_window_no_new_run', local_hour=local_hour)
        return 2
    plan = json.loads((HERE / 'locate-plan.json').read_text())
    for directory_key, members_key in [('candidate', 'candidate_members'), ('control', 'control_members')]:
        directory = ROOT / plan[directory_key]
        members = {str(p.relative_to(directory)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in directory.rglob('*') if p.is_file()}
        assert members == plan[members_key], directory_key + ' changed after freeze'
    label = plan['run_label']
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + label)), 'A locate run already exists; do not duplicate it.'
    command = [str(PYTHON), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
               '--time-scale', '2.5', '--bundle', plan['candidate'], '--label', label, *plan['tasks']]
    event('single_locate_launch', tasks=len(plan['tasks']), estimated_hours=plan['estimated_local_hours'])
    result = subprocess.run(command, cwd=ROOT)
    event('locate_process_finished', exit_code=result.returncode)
    if result.returncode:
        return result.returncode  # Preserve failure; no automatic retry.
    subprocess.run([str(PYTHON), str(HERE / 'read_local_comparison.py'),
                    '--kind', 'locate', '--run', label], cwd=ROOT, check=True)
    event('locate_evidence_recorded')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
