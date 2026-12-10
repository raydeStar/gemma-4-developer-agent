"""Freeze two already-exposed public inputs from completed artifacts, CPU only.

Snapshot archives are hashed as opaque bytes. No extraction, task dataset,
reference/test patch, verifier log, holdout or live job data is opened.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TASKS = {'rich_4006', 'fastapi_14786'}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
            time.sleep(.001)  # One polite reader; the active experiment keeps its chair.
    return result.hexdigest()


def reference(path, expected=None):
    full = ROOT / path
    result = {'path': full.relative_to(ROOT).as_posix(), 'sha256': digest(full)}
    if expected:
        assert result['sha256'] == expected, 'COMPLETED_ARTIFACT_CHANGED:' + str(path)
    return result


def main():
    destination = HERE / 'public-bindings.json'
    assert not destination.exists(), 'This input freeze is already recorded; do not rerun it unchanged.'
    start = time.monotonic()
    inventory_path = ROOT / 'experiments/b00-localization-audit/inventory.json'
    inventory = json.loads(inventory_path.read_bytes())
    entries = [e for e in inventory['entries']
               if e['task_id'] in TASKS and e['stratum'] == 'comparison_first_pass']
    assert {e['task_id'] for e in entries} == TASKS and len(entries) == 2
    plan_path = ROOT / 'scratch/v25-compile-20261007T2136-r3/paired-screen-compiled.json'
    plan = json.loads(plan_path.read_bytes())
    rows = []
    for entry in entries:
        tid = entry['task_id']
        selected = next(t for t in plan['tasks'] if t['task_id'] == tid)
        trace_ref = reference(entry['trace_path'], entry['trace_sha256'])
        metadata_ref = reference(entry['metadata_path'], entry['metadata_sha256'])
        run_ref = reference(entry['run_manifest_path'], entry['run_manifest_sha256'])
        trace = json.loads((ROOT / entry['trace_path']).read_bytes())
        metadata = json.loads((ROOT / entry['metadata_path']).read_bytes())
        run = json.loads((ROOT / entry['run_manifest_path']).read_bytes())
        assert metadata['task_id'] == run['task'] == tid
        assert metadata['experiment_id'] == 'B00-neutral'
        prompts = [s for s in trace['steps'] if s.get('extra', {}).get('event_type') == 'task_prompt']
        assert len(prompts) == 1, 'EXACT_PUBLIC_PROMPT_NOT_IDENTIFIED'
        prompt = prompts[0]['message']
        assert isinstance(prompt, str) and 'Problem Statement:' in prompt and '## Task Budget' in prompt
        statement = prompt.split('Problem Statement:', 1)[1].split('## Task Budget', 1)[0].strip()
        prompt_raw, statement_raw = prompt.encode(), statement.encode()
        local = HERE / 'public-inputs' / tid
        local.mkdir(parents=True, exist_ok=False)
        (local / 'archived-agent-prompt.txt').write_bytes(prompt_raw)
        (local / 'archived-statement.txt').write_bytes(statement_raw)
        if tid == 'rich_4006':
            assert hashlib.sha256(prompt_raw).hexdigest() == 'fbd648965fc6d42e4ee2bae84b072ce0f6e71c57517fe3a8ce1a727ff9d044c8'
        snapshot = ROOT / 'official/competition/snapshots' / (tid + '.tgz')
        snapshot_ref = reference(snapshot.relative_to(ROOT))
        control_ref = selected['historical_verifier_receipt']
        manifest_ref = selected['historical_verifier_manifest']
        reference(control_ref['path'], control_ref['sha256'])
        reference(manifest_ref['path'], manifest_ref['sha256'])
        controls = json.loads((ROOT / control_ref['path']).read_bytes())
        verifier_manifest = json.loads((ROOT / manifest_ref['path']).read_bytes())
        assert controls['qualified'] and not controls['unchanged']['resolved'] and controls['reference']['resolved']
        known_public_fields = {'instance_id': tid, 'repo': selected['repository']}
        # Do not turn absent source metadata into guessed empty/default values.
        for container in (trace, trace.get('metadata', {}), prompts[0].get('extra', {})):
            if isinstance(container, dict):
                for name in ('base_commit', 'version', 'hints_text'):
                    if name in container:
                        known_public_fields[name] = container[name]
        missing = [k for k in ('base_commit', 'version', 'hints_text') if k not in known_public_fields]
        rows.append({
            'task_id': tid, 'repository': selected['repository'],
            'prior_exposure': 'CONSUMED_DESIGN_EXPOSED_DEVELOPMENT_ONLY',
            'fresh_validation': False, 'archived_holdout_flag': metadata['holdout'],
            'current_opaque_exclusion_attestation': None,
            'source_snapshot': {**snapshot_ref, 'bytes': snapshot.stat().st_size,
                                'inspection': 'OPAQUE_BYTES_ONLY_NO_EXTRACTION',
                                'historical_control_snapshot_sha256': None},
            'archived_prompt': {**reference((local / 'archived-agent-prompt.txt').relative_to(ROOT)),
                                'characters': len(prompt), 'trace_step': prompts[0]['step_id']},
            'archived_statement': {**reference((local / 'archived-statement.txt').relative_to(ROOT)),
                                   'characters': len(statement)},
            'known_public_task_fields': known_public_fields, 'missing_public_task_fields': missing,
            'completed_trace': trace_ref, 'completed_metadata': metadata_ref, 'completed_run_manifest': run_ref,
            'historical_verifier_control_receipt': control_ref, 'historical_verifier_manifest': manifest_ref,
            'historical_control_outcomes': {k: {n: controls[k][n] for n in ('resolved', 'test_exit_code', 'duration_seconds')}
                                            for k in ('unchanged', 'reference')},
            'historical_evaluator_profile': {'sandbox_profile': run['sandbox_profile'],
                'image_id': verifier_manifest['image_id'], 'wheel_source': verifier_manifest['wheel_source'],
                'tasks_sha256_from_saved_record': verifier_manifest['tasks_sha256'],
                'cache_directory': verifier_manifest['cache_tmpdir'], 'current_qualification': 'UNVERIFIED'},
            'historical_model': {'profile': run['profile'], 'actual_model_repo': run['actual_model_repo'],
                                'artifact_sha256_from_saved_record': run['artifact_sha256'],
                                'current_runtime_binding': None, 'hosted_parity': 'NOT_ESTABLISHED'},
            'remaining_input_blockers': missing + ['historical_snapshot_identity_unrecorded',
                'current_verifier_profile_qualification_unverified', 'current_exclusion_attestation_absent'],
        })
    receipt = {'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'status': 'PUBLIC_INPUT_RECOVERY_COMPLETE',
               'inventory': reference(inventory_path.relative_to(ROOT)), 'paired_plan': reference(plan_path.relative_to(ROOT)),
               'task_count': 2, 'repository_count': 2, 'rows': rows,
               'meaning': 'Exact consumed public prompts and current opaque snapshot identities recovered. Historical controls are preserved; current admission/qualification is not inferred.',
               'elapsed_seconds': time.monotonic()-start, 'CPU_workers': 1,
               'model_requests': 0, 'graders': 0, 'containers': 0, 'installs': 0, 'uploads': 0,
               'Kaggle_status_calls': 0, 'restricted_content_read': False}
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'status': receipt['status'], 'rows': [
        {'task_id': r['task_id'], 'snapshot_sha256': r['source_snapshot']['sha256'],
         'prompt_sha256': r['archived_prompt']['sha256'], 'missing_fields': r['missing_public_task_fields']}
        for r in rows], 'elapsed_seconds': receipt['elapsed_seconds'], 'model_requests': 0}, indent=2))


if __name__ == '__main__':
    main()
