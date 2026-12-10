"""Owner's revised local queue: existing guard, one timing run, then frozen locate."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PYTHON = ROOT / '.venv-kaggle/Scripts/python.exe'
GUARD = ROOT / 'eval/dev-loop/20261012-1156-ts25-heldout-editguard-r1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_members(directory, expected):
    actual = {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob('*') if p.is_file()}
    assert actual == expected, 'Candidate changed after freeze: ' + str(directory)


def main():
    journal = HERE / 'corrected-priority-sequence-events.jsonl'
    with journal.open('x') as stream:
        stream.write('')
    def event(action, **values):
        record = {'utc': datetime.now(timezone.utc).isoformat(), 'action': action, **values}
        with journal.open('a') as stream:
            stream.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)
    plan_path = HERE / 'timeout-fit-owner-corrected-plan.json'
    plan = json.loads(plan_path.read_text())
    plan_hash = sha(plan_path)
    compilation = json.loads((HERE / 'timeout-fit-compile.json').read_text())
    assert all(row['compiled'] and row['model_calls'] == 0 for row in compilation['rows'])
    event('wait_for_existing_guard', plan_sha256=plan_hash)
    deadline = time.monotonic() + 2 * 3600
    while time.monotonic() < deadline:
        try:
            guard_record = json.loads((GUARD / 'run.json').read_text())
        except json.JSONDecodeError:
            time.sleep(30)
            continue
        if guard_record.get('finished_utc'):
            break
        time.sleep(30)
    else:
        event('guard_wait_deadline_no_new_run')
        return 2
    assert sha(plan_path) == plan_hash
    readout_path = HERE / 'editguard-readout.json'
    if not readout_path.exists():
        subprocess.run([str(PYTHON), str(HERE / 'read_local_comparison.py'), '--kind', 'editguard',
                        '--run', str(GUARD)], cwd=ROOT, check=True)
    readout = json.loads(readout_path.read_text())
    assert readout['candidate_run_sha256'] == sha(GUARD / 'run.json')
    if guard_record.get('aborted'):
        event('guard_aborted_review_needed', reason=guard_record['aborted'])
        return 2
    a, b = readout['matched']['baseline'], readout['matched']['candidate']
    use_guard = (b['rejected_edits'] < a['rejected_edits'] and b['spiral_calls'] < a['spiral_calls']
                 and b['resolved'] >= a['resolved']
                 and not readout['missing_candidate'] and readout['candidate_all_returned']['returned'] == 54)
    choice_key = 'owner_guard_signal_pass' if use_guard else 'otherwise'
    choice = plan['candidate_choices'][choice_key]
    for item in plan['candidate_choices'].values():
        validate_members(ROOT / item['directory'], item['members'])
    selected = {'utc': datetime.now(timezone.utc).isoformat(), 'choice': choice_key,
                'candidate': choice['directory'], 'members': choice['members'],
                'plan_sha256': plan_hash, 'guard_readout_sha256': sha(readout_path),
                'basis': 'Newer owner brief rule predates guard outcomes. Correcting mistaken carry-forward of the older timeout requirement; partial fit5 outcomes did not select or tune this candidate.',
                'upload_authorized': False}
    with (HERE / 'timeout-fit-owner-corrected-selection.json').open('x') as stream:
        json.dump(selected, stream, indent=2)
    label = plan['run_label']
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + label)), 'Timing attempt already exists'
    if not 6 <= datetime.now().astimezone().hour < 16:
        event('outside_daytime_window_no_timing_run')
        return 2
    command = [str(PYTHON), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
               '--engine', 'llama', '--concurrency', '1', '--heldout-set', 'heldout',
               '--time-scale', '2.5', '--bundle', choice['directory'], '--label', label, *plan['tasks']]
    event('single_timing_launch', candidate=choice['directory'], tasks=len(plan['tasks']))
    result = subprocess.run(command, cwd=ROOT)
    event('timing_process_finished', exit_code=result.returncode)
    if result.returncode:
        return result.returncode
    directories = list((ROOT / 'eval/dev-loop').glob('*-' + label))
    assert len(directories) == 1
    run = directories[0]
    record = json.loads((run / 'run.json').read_text())
    assert record.get('finished_utc') and record['tasks'] == plan['tasks']
    for key, value in plan['settings'].items():
        assert record[key] == value, 'Timing settings drift: ' + key
    validate_members(ROOT / choice['directory'], choice['members'])
    projector = ROOT / plan['projection']['script']
    assert sha(projector) == plan['projection']['sha256']
    for cap in (5, 4):
        args = [str(PYTHON), str(projector), str(run), '--tasks', '129', '--overhead', '2', '--scale', '2.5']
        if cap == 4:
            args += ['--cap', '4']
        projection = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=True)
        with (HERE / f'timeout-guard-fit-projection-cap{cap}.txt').open('x') as stream:
            stream.write(projection.stdout)
    event('timing_projection_recorded', run=str(run.relative_to(ROOT)), note='Eligibility and exact archive still require review; no upload.')
    if record.get('aborted'):
        event('timing_aborted_no_locate_launch')
        return 2
    locate = json.loads((HERE / 'locate-plan.json').read_text())
    for directory_key, members_key in [('candidate', 'candidate_members'), ('control', 'control_members')]:
        validate_members(ROOT / locate[directory_key], locate[members_key])
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + locate['run_label'])), 'Locate already attempted'
    if not 6 <= datetime.now().astimezone().hour < 16:
        event('outside_daytime_window_no_locate_run')
        return 2
    event('single_locate_launch', tasks=len(locate['tasks']))
    result = subprocess.run([str(PYTHON), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
                             '--time-scale', '2.5', '--bundle', locate['candidate'],
                             '--label', locate['run_label'], *locate['tasks']], cwd=ROOT)
    event('locate_process_finished', exit_code=result.returncode)
    if result.returncode:
        return result.returncode
    subprocess.run([str(PYTHON), str(HERE / 'read_local_comparison.py'), '--kind', 'locate',
                    '--run', locate['run_label']], cwd=ROOT, check=True)
    event('local_priority_queue_finished')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
