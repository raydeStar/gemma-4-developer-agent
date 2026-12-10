"""Seal the CPU-prepared continuation and record preserved history identities."""
from datetime import datetime, timezone
from pathlib import Path
import json

from common import HERE, ROOT, check, load, ref, save


def main():
    plan = load(HERE / 'plan.json')
    old = ROOT / 'experiments/replay-adherence-2026-10-03-r2'
    audit = ROOT / 'experiments/replay-transport-audit-2026-10-05'
    counts = {}
    for category in ['metadata_refs', 'protected_refs', 'prior_artifact_refs']:
        for item in plan[category]:
            check(item)
        counts[category] = len(plan[category])
    prior_seal = load(old / 'seal.json')
    for item in prior_seal['inputs']:
        check(item)
    inventory = load(audit / 'inventory.json')
    for path, digest in inventory.items():
        check({'path': path, 'sha256': digest})
    prior_files = [p for p in old.rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    audit_refs = [ref(audit / 'inventory.json')] + [{'path': path, 'sha256': digest} for path, digest in inventory.items()]
    save(HERE / 'preservation-receipt.json', {
        'kind': 'R3_PREPARATION_PRESERVES_HISTORY', 'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'protected_files': counts['protected_refs'], 'prior_artifacts': counts['prior_artifact_refs'],
        'r2_sealed_inputs': len(prior_seal['inputs']), 'transport_audit_inventory_entries': len(inventory),
        'r2_current_artifacts': [ref(p) for p in sorted(prior_files)], 'audit_refs': audit_refs,
        'all_unchanged': True, 'real_model_requests': 0})
    native = load(HERE / 'transport-cpu-receipt.json')
    owner = load(HERE / 'cpu-owner-receipt.json')
    compiler = load(HERE / 'cpu-receipt.json')
    assert native['passed'] and owner['passed'] and compiler['matches_prior_compiler_exports']
    save(HERE / 'continuation-decision.json', {
        'kind': 'SYMMETRIC_WIRE_CORRECTION_FULL_PANEL_REPLACEMENT',
        'prepared_at_utc': datetime.now(timezone.utc).isoformat(),
        'previous_attempt': plan['continuation']['previous_result'],
        'previous_attempt_generation_requests': 0,
        'cpu_authorization': plan['authorization'], 'gpu_execution_authorized': False,
        'archives_unchanged': True, 'candidate_prompt_unchanged': True,
        'changed_contract': plan['transport']['correction'],
        'new_runtime_comparison': True, 'native_cpu_canary': ref(HERE / 'transport-cpu-receipt.json'),
        'schedule_and_gates_unchanged': True, 'automatic_retry': False,
        'rubric_before': plan['rubric_before'], 'rubric_after': plan['rubric_before'],
        'repository_task_screen_admitted': False, 'promotion_eligible': False,
        'missing_evidence': plan['missing_gates'],
        'learning_question': plan['hypothesis'],
        'next_action': 'After a separate GPU-ready continuation decision and fresh preflight, run one frozen synthetic panel; exact repeat only if its unchanged gates pass.'})
    runtime = load(HERE / 'runtime.json')
    assert runtime == load(old / 'runtime.json'), 'Runtime settings changed during preparation'
    known = {item['path'] for item in runtime['assets']}
    for item in native['native_inputs']:
        if '/e03i-live-key-runtime/' in item['path'] and item['path'] not in known:
            runtime['assets'].append(item)
            known.add(item['path'])
    # Runtime sampling and server argv are identical; only missing dependency pins
    # are added. A polished manifest cannot change the instrument's settings.
    with (HERE / 'runtime.json').open('w', encoding='utf-8') as stream:
        json.dump(runtime, stream, indent=2)
        stream.write('\n')
    runbook = load(old / 'runbook.json')
    for key in ['cpu_preflight_command', 'launch_command_after_user_gpu_ready', 'output_directory', 'results_file']:
        runbook[key] = runbook[key].replace('replay-adherence-2026-10-03-r2', HERE.name)
    runbook['status'] = 'CPU_PREPARED_GPU_HELD'
    runbook['launch_conditions'] = ['Explicit user GPU-ready continuation decision for R3',
        'At least 21500 MiB free VRAM', 'Identity and current-ledger preflight still passes',
        'No previous R3 attempt directory or result',
        'All twelve live template/tokenizer checks match CPU evidence before generation, within the 120-second setup ceiling']
    runbook['non_generation_transport_calls'] = {'maximum': 24, 'per_request_timeout_seconds': 5,
        'inside_setup_ceiling': True, 'retries': 0, 'generation_on_failure': False}
    runbook['result_authority'] = 'Read results.json and transport/capture receipts; a zero launcher exit alone does not establish success.'
    save(HERE / 'runbook.json', runbook)
    excluded = {'seal.json', 'readiness.json', 'REPORT.md', 'package-manifest.json', 'study-package.zip'}
    inputs = [ref(p) for p in sorted(HERE.rglob('*')) if p.is_file()
              and '__pycache__' not in p.parts and p.name not in excluded]
    save(HERE / 'seal.json', {'kind': 'PRE_OUTCOME_R3_EXECUTION_SEAL',
        'sealed_at_utc': datetime.now(timezone.utc).isoformat(), 'inputs': inputs,
        'rubric': plan['rubric_before'], 'gpu_execution_held': True})
    print(json.dumps({'sealed_inputs': len(inputs), 'protected_files': counts['protected_refs'],
                      'prior_artifacts': counts['prior_artifact_refs'], 'prior_sealed_inputs': len(prior_seal['inputs']),
                      'transport_audit_entries': len(inventory), 'inference_requests': 0,
                      'quip': 'The old envelopes remain unopened and accounted for.'}))


if __name__ == '__main__':
    main()
