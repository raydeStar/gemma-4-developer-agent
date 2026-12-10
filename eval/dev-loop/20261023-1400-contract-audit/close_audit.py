"""Close the bounded audit and bind its persisted receipts, without reruns."""
from datetime import datetime, timezone
from collections import Counter
from prepare_audit import OUT, load, save, sha


def main():
    plan = load(OUT / 'plan.json')
    summary = load(OUT / 'mechanical-summary-v2.json')
    integrity = load(OUT / 'integrity-closeout.json')
    load(OUT / 'contract-audit.json')
    assert len(summary['runs']) == 48
    assert all(r['state'] == 'FINISHED' for r in summary['runs'])
    assert not integrity['input_mismatches']
    assert integrity['prior_files_checked'] == 191
    for run in summary['runs']:
        assert sha(OUT / 'logs' / (run['run_id'] + '.txt')) == run['log_sha256']
    ended = datetime.now(timezone.utc)
    elapsed = (ended - datetime.fromisoformat(plan['started_utc'])).total_seconds()
    files = {str(p.relative_to(OUT)): sha(p) for p in OUT.rglob('*')
             if p.is_file() and 'public' not in p.relative_to(OUT).parts
             and '__pycache__' not in p.relative_to(OUT).parts}
    save(OUT / 'closeout.json', {
        'started_utc': plan['started_utc'], 'closed_utc': ended.isoformat(),
        'audit_elapsed_seconds': elapsed, 'within_one_hour': elapsed <= 3600,
        'decision': 'PARK_SIMPLE_NATIVE_TEST_SELECTION',
        'completed_invocations': 48, 'task_pairs': 8, 'repositories': 7,
        'incremental_pair_separation': 0,
        'pair_separated_by_both': 'packaging_73; dictionary-shape regression signal, not the certified override witness',
        'pytest_exit_counts': dict(Counter(str(r['pytest_exit']) for r in summary['runs'])),
        'runtime_seconds_after_copy': summary['runner_wall_seconds'] - summary['fixture_copy_wall_seconds'],
        'post_run_source_hash_status': 'UNVERIFIED_SCRATCH_UNAVAILABLE; all expected copied files absent at post-run inspection',
        'package_module_inventory': '42 runs with expected roots; six Jinja inventories unverified due package-key mismatch, changed-file paths observed',
        'prior_frozen_inputs_unchanged': 191,
        'inference_calls': 0, 'gpu_allocations': 0, 'training': False,
        'uploads': 0, 'retries': 0, 'dependency_installs': 0,
        'audit_code_command_errors': 'An initial analysis-script launch used a nonexistent .venv, then used existing .venv-kaggle; these were not experiment retries. Schema-inspection errors did not execute tests.',
        'files': files})
    print('Closed in %.2f minutes; 48 runs retained, no incremental separation. The ledger declines a victory lap.' % (elapsed / 60))


if __name__ == '__main__':
    main()
