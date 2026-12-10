"""Continue the owner-approved locate panel after reviewing the timing error."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'dev/loop'))
import run_local
from review_segmented_timing import sha, stable_runtime


def main():
    plan_path = HERE / 'locate-plan.json'
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    timing_path = HERE / 'timeout-guard-fit-segmented-review.json'
    timing = json.loads(timing_path.read_text(encoding='utf-8'))
    assert timing['returned'] == timing['distinct_returned'] == timing['scheduled'] == 54
    assert timing['complete_timing_rows'] and not timing['failed_groups']
    assert timing['infrastructure_error_rows'] == ['sqlfluff_4778']
    adjudication_path = HERE / 'timing-4778-error-adjudication-20261012.json'
    adjudication = json.loads(adjudication_path.read_text(encoding='utf-8'))
    for item in adjudication['references']:
        assert sha(ROOT / item['path']) == item['sha256']
    events = [json.loads(line) for line in (HERE / 'owner-resumed-sequence-events.jsonl').read_text().splitlines() if line.strip()]
    assert events[-1]['action'] == 'infrastructure_review_needed_no_automatic_next_run'
    assert not list((ROOT / 'eval/dev-loop').glob('*-' + plan['run_label'])), 'Locate already attempted'
    assert 6 <= datetime.now().astimezone().hour < 16, 'Outside the approved daytime launch window'
    manifest = json.loads((HERE / 'timeout-continuation-authorized-20261012.json').read_text())
    for path, expected in manifest['source_hashes'].items():
        assert sha(ROOT / path) == expected, 'Runtime source drift: ' + path
    for directory_key, member_key in [('candidate', 'candidate_members'), ('control', 'control_members')]:
        directory = ROOT / plan[directory_key]
        actual = {path.relative_to(directory).as_posix(): sha(path) for path in directory.rglob('*') if path.is_file()}
        assert actual == plan[member_key], 'Frozen bundle changed'
    baseline = json.loads(Path(plan['baseline_run']).joinpath('run.json').read_text())
    assert sha(Path(plan['baseline_run']) / 'run.json') == plan['baseline_run_sha256']
    run_local.configure_heldout_source('heldout')
    groups = run_local.task_routes(plan['tasks'], harness='0213live')
    assert {key: route['python'] for key, route in groups.items()} == baseline['runtime_by_group']
    identities = run_local.capture_runtime_identities(groups)
    assert stable_runtime(identities) == stable_runtime(baseline['runtime_identities']), 'Live runtime drift'
    gpu_memory = run_local.gpu_used_mib()
    assert gpu_memory < 4096, 'GPU is occupied; do not compete for the silverware'
    receipt = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'authorization': 'Original owner brief and owner GPU-clearance message; frozen locate panel, once only.',
        'timing_review': {'path': timing_path.relative_to(ROOT).as_posix(), 'sha256': sha(timing_path)},
        'error_review': {'path': adjudication_path.relative_to(ROOT).as_posix(), 'sha256': sha(adjudication_path)},
        'plan_sha256': sha(plan_path), 'launch_script_sha256': sha(Path(__file__)),
        'matching_live_runtime_identities': len(identities), 'runtime_identities': identities,
        'gpu_memory_used_mib': gpu_memory, 'tasks': plan['tasks'], 'run_label': plan['run_label'],
        'candidate': plan['candidate'], 'settings': plan['settings'],
        'timing_retry': False, 'upload_authorized': False,
    }
    with (HERE / 'locate-after-error-preflight-20261012.json').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'action': 'single_frozen_locate_launch_after_error_review', 'tasks': len(plan['tasks']),
                      'matching_live_runtime_identities': len(identities), 'gpu_memory_used_mib': gpu_memory}), flush=True)
    python = ROOT / '.venv-kaggle/Scripts/python.exe'
    result = subprocess.run([str(python), str(ROOT / 'dev/loop/run_local.py'), '--harness', '0213live',
                             '--engine', 'llama', '--concurrency', '1', '--heldout-set', 'heldout',
                             '--time-scale', '2.5', '--bundle', plan['candidate'],
                             '--label', plan['run_label'], *plan['tasks']], cwd=ROOT)
    with (HERE / 'locate-after-error-process-exit-20261012.json').open('x', encoding='utf-8') as stream:
        json.dump({'at_utc': datetime.now(timezone.utc).isoformat(), 'exit_code': result.returncode,
                   'automatic_retry': False}, stream, indent=2)
    if result.returncode:
        return result.returncode
    subprocess.run([str(python), str(HERE / 'read_local_comparison.py'), '--kind', 'locate',
                    '--run', plan['run_label']], cwd=ROOT, check=True)
    print('The original panel is served; no extra course was slipped into the order.', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
