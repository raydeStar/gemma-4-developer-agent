"""Summarize CPU preparation without turning candidates into qualified training data."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = HERE / 'test-source-review'


def main():
    summaries = [json.loads(p.read_text()) for p in sorted((SOURCE / 'validation').glob('*/summary.json'))]
    kept = [row for row in summaries if row['status'] == 'kept']
    stamp = datetime.now(timezone.utc)
    filename = 'prep-checkpoint-' + stamp.strftime('%H%M%S') + '.json'
    mean_task_hours = 5.430083333333333 / 54  # Today A: all 54 editguard result wall times, including failures/timeouts.
    report = {'at_utc': stamp.isoformat(), 'state': 'PREPARATION_PARTIAL_NOT_GENERATION_READY',
              'teacher_pipeline': 'STOPPED_NO_NEW_BUILDS_PULLS_PAID_CALLS', 'off_policy_sft': 'STOPPED',
              'first_source': {'source': 'SWE-bench train', 'rows': 19008, 'nonempty_test_patches': 0,
                               'attempted_repositories': 5, 'qualified': 0, 'state': 'REJECTED_NO_VERIFIER',
                               'original_receipts_preserved': True},
              'current_source': {'source': 'Public SWE-bench test split assigned to training after reserve checks',
                                 'candidate_count': 234, 'completed_control_summaries': len(summaries),
                                 'qualified': len(kept), 'target_qualified': [200, 300],
                                 'counts': dict(Counter(row['status'] + ':' + row['reason'] for row in summaries)),
                                 'qualified_by_repository': dict(Counter(row['repo'] for row in kept)),
                                 'remaining_controls_may_still_be_running': True},
              'prepared': {'selector_synthetic_tests_passed': 6, 'admission_synthetic_tests_passed': 3,
                           'renderer_tokenizer_selftests_passed': 11, 'exact_deploy_schema_tools': 13,
                           'attempts_per_task': 3, 'maximum_kept_trajectories_per_task': 2, 'own_thoughts_in_loss': True,
                           'final_official_verification_required': True, 'all_attempts_accounted_for': True},
              'generation_cost': {'original_budget_cu': 50, 'measurement': 'Same-day 31B editguard, 54 tasks, 5.43008 summed task wall hours',
                                  'assumed_rate_cu_per_hour': 6.77, 'assumed_setup_hours': 0.5,
                                  'illustrative_range_cu': [(200 * 3 * mean_task_hours / 6 + 0.5) * 6.77,
                                                           (300 * 3 * mean_task_hours / 3 + 0.5) * 6.77],
                                  'caveat': 'Different training tasks and concurrency may change throughput substantially. This is not a firm quote or launch.'},
              'training_recipe': {'rank': 16, 'learning_rate': 5e-5, 'epochs': 1, 'budget_cu': 20},
              'evaluation': {'budget_cu': 20, 'gate': 'Adapter beats base on paired heldout without more timeouts; report repeated/invalid calls and long generations'},
              'remaining_blockers': ['200-300 qualified environments not yet obtained.',
                  'Pytest base-version metadata and pylint build dependencies need separately versioned forward-only preparation.',
                  'Exact request/response collector and artifact-hash verification are not integrated with the new selector.',
                  'Reserve check and freeze must be repeated on the final admitted roster.',
                  'A rejected locate-guard; choose deploy bundle before paid generation, without silently promoting it.',
                  'Reconcile generation cost with the owner before paid launch.'],
              'fresh_model_calls': 0, 'paid_generation_or_training_launched': False}
    (HERE / filename).write_text(json.dumps(report, indent=2))
    print(json.dumps({'receipt': filename, 'qualified': len(kept), 'completed_summaries': len(summaries),
                      'generation_cost_range_cu': report['generation_cost']['illustrative_range_cu']}))


if __name__ == '__main__': main()
