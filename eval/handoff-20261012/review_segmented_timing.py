"""Join preserved measurements, never rewrite an interrupted run's history."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from review_timeout_fit import ROOT, HERE, assess_rows, sha, stable_runtime


def reconcile_segments(original_rows, continuation_rows, manifest, expected):
    """Require exactly the declared rows in each segment before combining them."""
    completed = manifest['completed_task_ids']
    pending = manifest['tasks']
    assert completed + pending == expected, 'Original order/cohort drift'
    assert len(set(expected)) == len(expected), 'Duplicate scheduled task'
    assert Counter(row['instance_id'] for row in original_rows) == Counter(completed), 'Preserved rows changed'
    assert Counter(row['instance_id'] for row in continuation_rows) == Counter(pending), 'Incomplete or duplicate continuation rows'
    replacements = manifest['authorized_replacement_task_ids']
    first_attempts = manifest['first_attempt_task_ids']
    assert replacements == ['pvlib_1213'], 'Replacement authorization changed'
    assert Counter(first_attempts + replacements) == Counter(pending), 'Attempt accounting mismatch'
    assert not set(completed) & set(pending), 'A completed task was rerun'
    return original_rows + continuation_rows


def validate_runtime_subset(original, continuation, manifest):
    """The continuation omits finished Marshmallow, so compare the actual routes."""
    routes = manifest['preflight']['runtime_by_group']
    assert continuation['runtime_by_group'] == routes, 'Continuation route drift'
    assert routes == {group: original['runtime_by_group'][group] for group in routes}
    required = set(routes.values())
    assert set(continuation['runtime_identities']) == required, 'Missing or extra runtime identity'
    reference = {python: original['runtime_identities'][python] for python in required}
    assert stable_runtime(continuation['runtime_identities']) == stable_runtime(reference), 'Runtime identity drift'


def read_rows(directory):
    rows, sources = [], []
    for path in sorted(directory.rglob('task_results.jsonl')):
        sources.append({'path': path.relative_to(ROOT).as_posix(), 'sha256': sha(path)})
        rows.extend(json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip())
    return rows, sources


def review(manifest_path, continuation_dir, output_path):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    plan_path = ROOT / manifest['source_plan']['path']
    assert sha(plan_path) == manifest['source_plan']['sha256']
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    assert sha(ROOT / manifest['pause_receipt']['path']) == manifest['pause_receipt']['sha256']
    for item in manifest['original_preserved_files']:
        assert sha(ROOT / item['path']) == item['sha256'], 'Preserved file changed: ' + item['path']
    for path, expected_hash in manifest['source_hashes'].items():
        assert sha(ROOT / path) == expected_hash, 'Source changed: ' + path
    original_dir = ROOT / manifest['original_run']
    original = json.loads((original_dir / 'run.json').read_text(encoding='utf-8'))
    continuation = json.loads((continuation_dir / 'run.json').read_text(encoding='utf-8'))
    assert not original.get('finished_utc'), 'Interrupted segment was rewritten as finished'
    assert continuation.get('finished_utc') and not continuation.get('aborted'), 'Continuation unfinished or aborted'
    assert continuation['label'] == manifest['run_label'] and continuation['tasks'] == manifest['tasks']
    for record in (original, continuation):
        assert record['bundle'].replace('\\', '/') == manifest['candidate']['directory']
        for key, expected in manifest['settings'].items():
            assert record[key] == expected, 'Settings drift: ' + key
    assert continuation['server_cmd'] == original['server_cmd'], 'Serving configuration changed'
    validate_runtime_subset(original, continuation, manifest)
    candidate = ROOT / manifest['candidate']['directory']
    actual = {path.relative_to(candidate).as_posix(): sha(path) for path in candidate.rglob('*') if path.is_file()}
    assert actual == manifest['candidate']['members'], 'Candidate changed'
    assert sha(ROOT / plan['projection']['script']) == plan['projection']['sha256']
    old_rows, old_sources = read_rows(original_dir)
    new_rows, new_sources = read_rows(continuation_dir)
    rows = reconcile_segments(old_rows, new_rows, manifest, plan['tasks'])
    result = assess_rows(rows, plan['tasks'], plan['projection'], manifest['settings']['time_scale'])
    failed_groups = {group: value.get('exit_code') for group, value in continuation['groups'].items()
                     if value.get('exit_code') != 0}
    assert set(continuation['groups']) == set(continuation['runtime_by_group']), 'Missing group completion'
    if failed_groups:
        result['decision'] = 'GROUP_FAILURE_REVIEW_REQUIRED; no upload-eligibility conclusion'
    result.update({
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'manifest': {'path': manifest_path.relative_to(ROOT).as_posix(), 'sha256': sha(manifest_path)},
        'segments': [{'path': manifest['original_run'], 'state': 'OWNER_INTERRUPTED', 'returned': len(old_rows),
                      'run_sha256': sha(original_dir / 'run.json')},
                     {'path': continuation_dir.relative_to(ROOT).as_posix(), 'state': 'FINISHED', 'returned': len(new_rows),
                      'run_sha256': sha(continuation_dir / 'run.json')}],
        'attempt_accounting': manifest['expected_totals_on_completion'],
        'replacement_authorization': manifest['authorization'],
        'original_interrupted_task': 'pvlib_1213',
        'source_result_files': old_sources + new_sources,
        'projection_assumptions': plan['projection'], 'failed_groups': failed_groups,
        'candidate': manifest['candidate']['directory'],
        'comparison_control_raw': {'scheduled': 54, 'returned': 53, 'resolved': 11, 'missing': ['sqlfluff_4753']},
        'caveat': 'The owner interruption remains a separate physical attempt. Projection uses eight preserved and46completed measurements; neither original run.json nor any result is rewritten. Runtime capture timestamps alone are ignored.',
        'upload_authorized': False, 'promotion_qualified': False,
    })
    with output_path.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write('\n')
    return result
