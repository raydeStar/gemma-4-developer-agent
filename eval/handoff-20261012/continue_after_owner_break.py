"""Run the explicitly cleared continuation once, then the original locate panel."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

from review_segmented_timing import ROOT, HERE, review, sha


def validate_members(directory, members):
    actual = {path.relative_to(directory).as_posix(): sha(path) for path in directory.rglob('*') if path.is_file()}
    assert actual == members, 'Frozen candidate changed: ' + str(directory)


def main():
    python = ROOT / '.venv-kaggle/Scripts/python.exe'
    manifest_path = HERE / 'timeout-continuation-authorized-20261012.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest_hash = sha(manifest_path)
    journal = HERE / 'owner-resumed-sequence-events.jsonl'
    with journal.open('x', encoding='utf-8') as stream:
        stream.write('')

    def event(action, **values):
        record = {'utc': datetime.now(timezone.utc).isoformat(), 'action': action, **values}
        with journal.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)

    label = manifest['run_label']
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + label)), 'Continuation already attempted'
    validate_members(ROOT / manifest['candidate']['directory'], manifest['candidate']['members'])
    for item in manifest['original_preserved_files']:
        assert sha(ROOT / item['path']) == item['sha256'], 'Preserved evidence changed'
    for path, expected in manifest['source_hashes'].items():
        assert sha(ROOT / path) == expected, 'Source drift: ' + path
    event('owner_authorized_single_continuation_launch', manifest_sha256=manifest_hash,
          preserved=8, first_attempts=45, authorized_interruption_replacement=['pvlib_1213'])
    command = [str(python), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
               '--engine', 'llama', '--concurrency', '1', '--heldout-set', 'heldout', '--time-scale', '2.5',
               '--bundle', manifest['candidate']['directory'], '--label', label, *manifest['tasks']]
    result = subprocess.run(command, cwd=ROOT)
    event('continuation_process_finished', exit_code=result.returncode)
    if result.returncode:
        return result.returncode
    assert sha(manifest_path) == manifest_hash
    directories = list((ROOT / 'eval/dev-loop').glob('*-' + label))
    assert len(directories) == 1
    assessment = review(manifest_path, directories[0], HERE / 'timeout-guard-fit-segmented-review.json')
    event('segmented_timing_review_recorded', decision=assessment['decision'],
          returned=assessment['returned'], resolved=assessment['resolved_raw_returned'])
    if assessment['failed_groups'] or assessment['infrastructure_error_rows']:
        event('infrastructure_review_needed_no_automatic_next_run')
        return 2
    locate = json.loads((HERE / 'locate-plan.json').read_text(encoding='utf-8'))
    for directory, members in [('candidate', 'candidate_members'), ('control', 'control_members')]:
        validate_members(ROOT / locate[directory], locate[members])
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + locate['run_label'])), 'Locate already attempted'
    if not 6 <= datetime.now().astimezone().hour < 16:
        event('outside_daytime_window_no_locate_launch')
        return 2
    event('single_frozen_locate_launch', tasks=len(locate['tasks']))
    result = subprocess.run([str(python), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
                             '--engine', 'llama', '--concurrency', '1', '--heldout-set', 'heldout',
                             '--time-scale', '2.5', '--bundle', locate['candidate'],
                             '--label', locate['run_label'], *locate['tasks']], cwd=ROOT)
    event('locate_process_finished', exit_code=result.returncode)
    if result.returncode:
        return result.returncode
    subprocess.run([str(python), str(HERE / 'read_local_comparison.py'), '--kind', 'locate',
                    '--run', locate['run_label']], cwd=ROOT, check=True)
    event('owner_resumed_queue_finished', note='No upload authorized; the ledger keeps its manners.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
