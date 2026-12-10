"""Create a dated CPU handoff; preserve the existing candidate and all old results."""
import datetime as dt
import hashlib
import json
from pathlib import Path

from screen_contract import HERE, ROOT, require


def ref(path):
    path = ROOT / path
    return {'path': path.relative_to(ROOT).as_posix(),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    old = ROOT / 'scratch/challenger-prep-20261007T1848'
    identity = json.loads((old / 'candidate-identity.json').read_bytes())
    original = json.loads((old / 'paired-screen-manifest.json').read_bytes())
    audit = json.loads((ROOT / 'scratch/paired-screen-handoff-20261007T2045/audit.json').read_bytes())
    tasks = []
    for selected in original['tasks']:
        receipt = selected['verifier_control_receipt']
        historical_manifest = str(Path(receipt).with_name('manifest.json')).replace('\\', '/')
        meta = json.loads((ROOT / historical_manifest).read_bytes())
        task = {'task_id': selected['task_id'], 'repository': selected['repository'],
                'role': selected['design_role'], 'prior_exposure': 'CONSUMED_DESIGN_EXPOSED',
                'fresh_validation': False, 'historical_independent_verifier_qualified': True,
                'negative_control_kind': selected['negative_control_kind'],
                'historical_verifier_receipt': ref(receipt),
                'historical_verifier_manifest': ref(historical_manifest),
                'historical_sandbox_profile': selected['sandbox_profile'],
                'historical_image_id': meta['image_id'], 'historical_wheel_source': meta['wheel_source'],
                'historical_cache_directory': meta['cache_tmpdir'],
                'current_snapshot_and_prompt_binding': None,
                'development_admission': 'UNVERIFIED_PENDING_OPAQUE_EXCLUSION_AND_LEDGER_RECONCILIATION'}
        if selected['task_id'] == 'rich_4006':
            task['archived_consumed_prompt_sha256'] = 'fbd648965fc6d42e4ee2bae84b072ce0f6e71c57517fe3a8ce1a727ff9d044c8'
        else:
            task['archived_consumed_prompt_sha256'] = None
        tasks.append(task)
    schedule = [{**row, 'attempt_id': f'A{i+1:02d}', 'trial': 1} for i, row in enumerate(original['first_pass_schedule'])]
    plan = {
        'schema_version': 1, 'id': 'reproducer-fidelity-v1-development-screen-cpu-handoff',
        'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'status': 'PREPARED_NOT_RUN_NOT_READY_TO_TEST',
        'supersedes_launch_detail_only': ref('scratch/challenger-prep-20261007T1848/paired-screen-manifest.json'),
        'hypothesis': original['hypothesis'], 'instruction_addition': identity['instruction_added'],
        'bundles': {
            'B00': {'archive': ref('runs/kaggle-neutral-package-20260926T115010522469Z/submission.zip'),
                    'member_sha256': identity['baseline_member_sha256']},
            'reproducer-fidelity-v1': {'archive': ref('scratch/challenger-prep-20261007T1848/reproducer-fidelity-v1/submission.zip'),
                    'member_sha256': identity['member_sha256']},
        },
        'exact_diff': ref('scratch/challenger-prep-20261007T1848/candidate-exact.diff'),
        'grounded_historical_diff': ref('scratch/challenger-prep-20261007T1848/grounded-exact.diff'),
        'not_revival_of_grounded_variant': True,
        'policy': ref('experiments/process-v1/policy.json'),
        'tasks': tasks, 'schedule': schedule, 'serial': True, 'automatic_retries': 0,
        'hard_cap_seconds': 2700, 'includes_startup_and_verification': True,
        'bundle_budget_source': 'Each archive/eval_config.yaml; no runner override fields',
        'requested_runtime': {'swegemma': 'retained V25 0.2.7', 'adk_submission': 'retained V25 0.2.11',
                              'model': 'gemma-4-31b-it-qat-w4a16-ct',
                              'all_non_instruction_agent_fields': 'Exact B00 bytes',
                              'actual_model_server_environment_receipt': None,
                              'hosted_parity': 'UNKNOWN',
                              'same_prompt_snapshot_tools_environment_per_pair': True},
        'normal_admission': {
            'dimensions': {'direct_evidence': 3, 'independent_corroboration': 3,
                           'shippability_and_parity': 3, 'risk_adjusted_value': 3, 'generalization': 3},
            'total': 15, 'decision': 'RESEARCH_ONLY; NOT_NORMAL_HOT_RUN_ELIGIBLE',
            'basis': {
                'direct_evidence': 'Repeated consumed Rich4006 diagnostic drift; no controlled instruction intervention.',
                'independent_corroboration': 'Separate first/repeat traces and formal-suite-PASS/task-FAIL counterexample.',
                'shippability_and_parity': 'Legal declarative instruction; archive/YAML validation, full V25 compilation absent.',
                'risk_adjusted_value': 'Bounded four-minute solve limits, regression control; extra verification cost unmeasured.',
                'generalization': 'Input fidelity and assertion checking form a recognizable failure class; transfer unmeasured.'},
            'historical_recovery_rubric': 'Unchanged; this is a separately identified instruction mechanism.',
            'override_authority': 'Current user authorizes CPU preparation only. Prior official upload exception does not authorize this screen.'},
        'prerequisites': {name: None for name in (
            'current_runtime_receipt', 'current_evaluator_receipt', 'current_task_binding_receipt',
            'opaque_exclusion_attestation', 'complete_metadata_reconciliation',
            'candidate_compile_receipt', 'screen_compute_authorization')},
        'outcomes': original['outcomes'], 'first_pass_gate': original['first_pass_gate'],
        'rejection': original['rejection'], 'next_stage': original['next_stage'],
        'no_repair_failure_for_infrastructure': True,
        'token_accounting': 'Thinking/answer tokens UNKNOWN unless reliably separated. Completion cap16384 is total output.',
        'cost_plan': {'solve_ceiling_seconds': 960, 'startup_allowance_seconds': 1200,
                      'verification_allowance_seconds': 540, 'status': 'PLANNING_ALLOWANCES_NOT_MEASUREMENTS',
                      'provider_gpu_minutes_used_by_this_preparation': 0,
                      'prior_provider_notebook_quota_minutes': 36.236/60,
                      'four_gpu_arithmetic_minutes_at_cap': 180,
                      'future_provider_quota_minutes': 'UNKNOWN; arithmetic is not accounting'},
        'evidence_sources': [ref(p) for p in (
            'experiments/correction-opportunity-2026-10-03/REPORT.md',
            'experiments/correction-opportunity-2026-10-03/goal-review.json',
            'experiments/b00-localization-audit/inventory.json',
            'experiments/public-contract-2026-10-03/eligibility-reconciliation.json',
            'scratch/local-lane-20261007T1801/original-screen-summary-r2.json',
            'scratch/paired-screen-handoff-20261007T2045/audit.json',
            'runs/repair-screen-audit-20261007T1604/tier0-final-verification.json',
            'tools/fast_tier_v6/bundle_config.py')],
        'launch_blocker_exact': {
            'old_v6_batch': 'Broad qualification plus many episodes; not the four-attempt manifest.',
            'old_v6_single_worker': 'Exists, but pins ADK0.2.12/GGUF and a caller-supplied numeric thinking cap; its SWE225 task bindings do not establish these public task bindings.',
            'historical_gguf_smoke': 'Frozen campaign; its admission reader opens holdout/raw task rows. Do not invoke it.',
            'V25_cli': 'Can select individual task IDs, but does not read episode limits from bundle or expose seed. An execution adapter must resolve the four limits and seed before dispatch; none is certified for this panel.',
            'Kaggle': 'Not a prerequisite for CPU preparation or local admission.'},
        'retained_v25_sources': audit['retained_v25_sources'],
        'execution_command': None,
        'execution_command_status': 'BLOCKED_BY_CURRENT_BINDINGS_ADMISSION_AND_COMPILE; do not fabricate a runnable repair command',
    }
    require(plan['bundles']['B00']['archive']['sha256'] == identity['baseline_archive_sha256'], 'Original B00 archive changed')
    require(plan['bundles']['reproducer-fidelity-v1']['archive']['sha256'] == identity['archive_sha256'], 'Frozen challenger changed')
    with (HERE / 'paired-screen.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    print('Frozen local screen. Four attempts; no fresh tasks and no compute spent.')


if __name__ == '__main__':
    main()
