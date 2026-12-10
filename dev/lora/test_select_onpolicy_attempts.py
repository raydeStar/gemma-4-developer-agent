from copy import deepcopy
import unittest
from select_onpolicy_attempts import select
from heldout_exclusions import excluded_ids


IDENTITY = {'model': 'synthetic-model', 'bundle_sha256': 'bundle', 'runtime_sha256': 'runtime', 'tools_sha256': 'tools'}
ROSTER = [{'instance_id': 'toy_1', 'status': 'kept'}]


def attempt(number=1, outcome='PASS'):
    return {'task': 'toy_1', 'attempt': number, 'outcome': outcome, 'identity': deepcopy(IDENTITY),
            'agent_patch_sha256': 'synthetic-agent-patch',
            'final_verification': {'resolved': True, 'test_exit_code': 0, 'tests': 2, 'sha256': 'verifier',
                                   'agent_patch_sha256': 'synthetic-agent-patch'},
            'wire_capture': {'complete': True, 'sha256': 'capture', 'origin': 'exact_request_response',
                             'assistant_model': 'synthetic-model', 'tools_sha256': 'tools'}}


class SelectorTests(unittest.TestCase):
    def test_reserved_metadata_is_rejected_even_if_marked_kept(self):
        reserved = next(iter(excluded_ids()))
        with self.assertRaisesRegex(ValueError, 'Reserved material'):
            select([{'instance_id': reserved, 'status': 'kept'}], [], IDENTITY)

    def test_failures_timeouts_and_missing_stay_in_denominator(self):
        kept, report = select(ROSTER, [attempt(), attempt(2, 'TIMEOUT')], IDENTITY)
        self.assertEqual(len(kept), 1)
        self.assertEqual(report['tasks']['toy_1']['solve_rate_per_scheduled_attempt'], 1 / 3)
        self.assertEqual(report['tasks']['toy_1']['timeouts'], 1)
        self.assertEqual(report['tasks']['toy_1']['missing'], 1)

    def test_cap_is_per_trajectory_chronological(self):
        kept, report = select(ROSTER, [attempt(3), attempt(1), attempt(2)], IDENTITY)
        self.assertEqual([row['attempt'] for row in kept], [1, 2])
        self.assertEqual(report['tasks']['toy_1']['solves'], 3)

    def test_unqualified_and_unknown_tasks_rejected(self):
        with self.assertRaises(ValueError):
            select([{'instance_id': 'toy_1', 'status': 'dropped'}], [], IDENTITY)
        row = attempt(); row['task'] = 'reserved_2'
        with self.assertRaises(ValueError):
            select(ROSTER, [row], IDENTITY)

    def test_duplicates_and_identity_drift_rejected(self):
        with self.assertRaises(ValueError):
            select(ROSTER, [attempt(), attempt()], IDENTITY)
        row = attempt(); row['identity']['model'] = 'teacher'
        with self.assertRaises(ValueError):
            select(ROSTER, [row], IDENTITY)

    def test_unbound_or_empty_final_verifier_rejected(self):
        for field, value in [('resolved', False), ('test_exit_code', 1), ('tests', 0),
                             ('agent_patch_sha256', 'different')]:
            row = attempt(); row['final_verification'][field] = value
            with self.assertRaises(ValueError):
                select(ROSTER, [row], IDENTITY)

    def test_reconstructed_or_wrong_model_captures_rejected(self):
        for field, value in [('complete', False), ('origin', 'reconstructed_atif'),
                             ('assistant_model', 'teacher'), ('tools_sha256', 'different')]:
            row = attempt(); row['wire_capture'][field] = value
            with self.assertRaises(ValueError):
                select(ROSTER, [row], IDENTITY)


if __name__ == '__main__':
    unittest.main()
