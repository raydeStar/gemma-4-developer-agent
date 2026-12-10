"""Synthetic CPU event/metadata tests, never real model or task execution."""
import copy
import json
import unittest

from screen_contract import HERE, ContractError, adjudicate, check

PLAN = json.loads((HERE / 'paired-screen.json').read_bytes())


def receipts():
    return [{**r, 'status': 'PASS', 'grade_verified': True, 'solve_wall_seconds': 100,
             'physical_model_calls': 20, 'completion_tokens': 2000,
             'termination': 'SUBMIT_PATCH', 'malformed_calls': 0,
             'protocol_or_context_error': False} for r in PLAN['schedule']]


class ScreenTests(unittest.TestCase):
    def test_actual_frozen_contract_and_bundle_limits(self):
        result = check(PLAN)
        self.assertEqual(result['changed_fields'], ['instruction'])
        self.assertEqual(result['repair_execution'], 'NOT_READY_TO_TEST')
        for budget in result['resolved_episode_budgets'].values():
            self.assertEqual(budget, dict(timeout_seconds=60, max_tool_calls=60, max_time_minutes=4, max_turns=40))

    def test_duplicate_attempt_rejected(self):
        p = copy.deepcopy(PLAN)
        p['schedule'][1]['attempt_id'] = 'A01'
        with self.assertRaises(ContractError):
            check(p)

    def test_top_level_budget_override_rejected(self):
        p = copy.deepcopy(PLAN)
        p['budget_overrides'] = {'max_time_minutes': 1}
        with self.assertRaises(ContractError):
            check(p)

    def test_per_attempt_budget_override_rejected(self):
        p = copy.deepcopy(PLAN)
        p['schedule'][0]['budgets'] = {'max_time_minutes': 1}
        with self.assertRaises(ContractError):
            check(p)

    def test_direct_runner_limit_rejected(self):
        p = copy.deepcopy(PLAN)
        p['max_time_minutes'] = 1
        with self.assertRaises(ContractError):
            check(p)

    def test_unmatched_seed_rejected(self):
        p = copy.deepcopy(PLAN)
        p['schedule'][1]['seed'] = 29
        with self.assertRaises(ContractError):
            check(p)

    def test_expanded_wall_cap_rejected(self):
        p = copy.deepcopy(PLAN)
        p['hard_cap_seconds'] = 3600
        with self.assertRaises(ContractError):
            check(p)

    def test_reused_task_cannot_be_fresh(self):
        p = copy.deepcopy(PLAN)
        p['tasks'][0]['fresh_validation'] = True
        with self.assertRaises(ContractError):
            check(p)

    def test_cleaner_calls_and_faster_ties_are_not_wins(self):
        rows = receipts()
        for r in rows:
            if r['arm'] != 'B00':
                r.update(solve_wall_seconds=10, physical_model_calls=2, completion_tokens=20)
            else:
                r['malformed_calls'] = 4
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'NO_RESOLVED_GAIN_NO_EXPANSION')

    def test_one_true_win_preserved_control_can_clear_first_pass(self):
        rows = receipts()
        rows[0]['status'] = 'FAIL'
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'FIRST_PASS_CLEARS_REQUEST_EXACT_REPEAT')
        self.assertEqual(adjudicate(PLAN, rows)['promotion'], 'NOT_AUTHORIZED')

    def test_faster_regression_rejected(self):
        rows = receipts()
        rows[1].update(status='FAIL', solve_wall_seconds=1)
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'REJECT_REPAIR_REGRESSION')

    def test_infrastructure_error_is_incomplete_not_repair_loss(self):
        rows = receipts()
        rows[1].update(status='ERROR', grade_verified=False, termination='MODEL_INITIALIZATION_ERROR')
        result = adjudicate(PLAN, rows)
        self.assertEqual(result['decision'], 'INCOMPLETE_NO_EXPANSION')
        self.assertEqual(result['infrastructure_or_unverified_attempts'], ['A02'])
        self.assertFalse(any(p['outcome'] == 'LOSS' for p in result['pairs']))

    def test_clean_budget_exhaustion_remains_graded_repair_failure(self):
        rows = receipts()
        rows[1].update(status='FAIL', termination='TIME_BUDGET_EXCEEDED')
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'REJECT_REPAIR_REGRESSION')

    def test_joint_success_cost_guard(self):
        rows = receipts()
        rows[0]['status'] = 'FAIL'
        rows[2]['completion_tokens'] = 2501
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'REJECT_CONTRACT_OR_COST')

    def test_unknown_cost_cannot_pass(self):
        rows = receipts()
        rows[0]['status'] = 'FAIL'
        rows[2]['completion_tokens'] = None
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'INCOMPLETE_NO_EXPANSION')

    def test_missing_attempt_preserved_without_retry(self):
        result = adjudicate(PLAN, receipts()[:3])
        self.assertEqual(result['missing_attempts'], ['A04'])
        self.assertEqual(result['decision'], 'INCOMPLETE_NO_EXPANSION')
        self.assertEqual(result['automatic_retries'], 0)

    def test_unverified_verdict_cannot_be_scored(self):
        rows = receipts()
        rows[0]['grade_verified'] = False
        with self.assertRaises(ContractError):
            adjudicate(PLAN, rows)

    def test_duplicate_result_cannot_inflate_denominator(self):
        rows = receipts()
        rows.append(copy.deepcopy(rows[0]))
        with self.assertRaises(ContractError):
            adjudicate(PLAN, rows)

    def test_nonfinite_cost_is_unknown(self):
        rows = receipts()
        rows[0]['status'] = 'FAIL'
        rows[2]['solve_wall_seconds'] = float('nan')
        self.assertEqual(adjudicate(PLAN, rows)['decision'], 'INCOMPLETE_NO_EXPANSION')


if __name__ == '__main__':
    unittest.main()
