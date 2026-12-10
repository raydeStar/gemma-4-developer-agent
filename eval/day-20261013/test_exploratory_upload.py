"""Synthetic upload boundary tests. No account, network, inference, or royal decree."""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import submit_exploratory_once as uploader


class FakeApi:
    def __init__(self):
        self.rows = []
        self.slots = 1
        self.uploads = 0
        self.failure = False
        self.on_limits = lambda: None

    def authenticate(self):
        pass

    def competition_submissions(self, competition):
        return self.rows

    def competition_get_submission_limits(self, competition):
        self.on_limits()
        return SimpleNamespace(num_allowed_now=self.slots, num_today=0, num_total=1)

    def competition_submit(self, archive, message, competition, quiet):
        self.uploads += 1
        if self.failure:
            raise TimeoutError('Synthetic ambiguous transport outcome')
        self.rows.append(SimpleNamespace(ref=123, description=message, status='SubmissionStatus.PENDING'))
        return SimpleNamespace(ref=123, message='accepted')


class ExploratoryUploadTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.api = FakeApi()
        self.factory_calls = 0
        self.proposal_path = self.root / 'proposal.json'
        archive = self.root / 'submission.zip'
        with zipfile.ZipFile(archive, 'w') as zipped:
            zipped.writestr('agent.yaml', 'synthetic: true\n')
        members = {'agent.yaml': hashlib.sha256(b'synthetic: true\n').hexdigest()}
        day = {key: True for key in ('same_local_runtime_settings', 'gate_a_no_freeze', 'gate_b_resolved',
                                     'gate_local_13_of_54', 'ready_to_prepare_exploratory_request')}
        day.update(archive_sha256=uploader.sha(archive), largest_fitting_cap_minutes=8, at_utc='old')
        self.proposal = {'workflow': 'day-20261013-exploratory-exception', 'competition': uploader.COMPETITION,
            'maximum_upload_attempts': 1, 'submission_slot_cost': 1, 'promotion_authorized': False,
            'change_final_selection': False, 'missing_normal_gates': ['Synthetic missing repeat'],
            'learning_question': 'Synthetic bounded question', 'interpretation_limits': 'No promotion',
            'hosted_compute_cost_note': 'One synthetic slot', 'upload_cap_minutes': 8,
            'archive_members': members, 'changed_members_after_measurement': [],
            'candidate_run': 'candidate', 'colab_current': 'current', 'colab_prior': 'prior'}
        self.proposal['archive'] = self.reference(archive)
        self.proposal['tested_archive'] = self.reference(archive)
        self.bind_json('day_readout', day)
        self.bind_json('normal_gate_result', {'decision': 'BLOCKED', 'blockers': ['Synthetic missing repeat']})
        self.bind_json('normal_gate_plan', {})
        self.bind_json('normal_gate_evidence', {})
        self.bind_json('compile_receipt', {'compiled': True, 'archive_sha256': uploader.sha(archive), 'member_sha256': members})
        self.approve()

    def reference(self, path):
        return {'path': path.relative_to(self.root).as_posix(), 'sha256': uploader.sha(path)}

    def bind_json(self, key, data):
        path = self.root / (key + '.json')
        path.write_text(json.dumps(data), encoding='utf-8')
        self.proposal[key] = self.reference(path)

    def approve(self):
        self.proposal_path.write_text(json.dumps(self.proposal), encoding='utf-8')
        self.authorization = uploader.sha(self.proposal_path)

    def factory(self):
        self.factory_calls += 1
        return self.api

    def submit(self, recheck=lambda *args: None):
        return uploader.submit(self.proposal_path, self.authorization, self.factory, self.root, recheck)

    def test_exact_approval_uploads_once_without_claiming_pending_is_scored(self):
        result = self.submit()
        self.assertEqual(self.api.uploads, 1)
        self.assertTrue(result['accepted_upload_confirmed'])
        self.assertFalse(result['hosted_score_confirmed'])
        self.assertFalse(result['final_selection_changed'])
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.submit()
        self.assertEqual(self.api.uploads, 1)

    def test_wrong_approval_and_false_day_gate_block_before_api(self):
        self.authorization = '0' * 64
        with self.assertRaisesRegex(ValueError, 'exact proposal'):
            self.submit()
        day = json.loads((self.root / 'day_readout.json').read_text())
        day['gate_b_resolved'] = False
        self.bind_json('day_readout', day)
        self.approve()
        with self.assertRaisesRegex(ValueError, 'day-A gates'):
            self.submit()
        self.assertEqual(self.factory_calls, 0)

    def test_artifact_drift_during_remote_preflight_stops_before_intent(self):
        self.api.on_limits = lambda: (self.root / 'compile_receipt.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'artifact changed'):
            self.submit()
        self.assertFalse((self.root / 'exploratory-upload-attempt.json').exists())
        self.assertEqual(self.api.uploads, 0)

    def test_pending_unknown_duplicate_and_quota_block_upload(self):
        for status in ('SubmissionStatus.PENDING', 'unexpected'):
            self.api.rows = [SimpleNamespace(status=status, description='previous')]
            with self.assertRaisesRegex(ValueError, 'pending or unknown'):
                self.submit()
        self.api.rows = [SimpleNamespace(status='SubmissionStatus.COMPLETE', description=self.proposal['archive']['sha256'])]
        with self.assertRaisesRegex(ValueError, 'already appears'):
            self.submit()
        self.api.rows = []
        self.api.slots = 0
        with self.assertRaisesRegex(ValueError, 'No submission slot'):
            self.submit()
        self.assertEqual(self.api.uploads, 0)

    def test_ambiguous_upload_is_preserved_and_never_retried(self):
        self.api.failure = True
        result = self.submit()
        self.assertEqual(result['exception_type'], 'TimeoutError')
        self.assertFalse(result['accepted_upload_confirmed'])
        self.assertFalse(result['automatic_retry'])
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.submit()
        self.assertEqual(self.api.uploads, 1)

    def test_member_mismatch_or_undeclared_derivation_blocks_before_api(self):
        self.proposal['archive_members'] = {}
        self.approve()
        with self.assertRaisesRegex(ValueError, 'Archive members'):
            self.submit()
        self.proposal['archive_members'] = json.loads((self.root / 'compile_receipt.json').read_text())['member_sha256']
        self.proposal['changed_members_after_measurement'] = ['agent.yaml']
        self.approve()
        with self.assertRaisesRegex(ValueError, 'Changes after measurement'):
            self.submit()
        self.assertEqual(self.factory_calls, 0)

    def test_failed_offline_recheck_blocks_before_api(self):
        def fail(*args):
            raise ValueError('Synthetic evidence failure')
        with self.assertRaisesRegex(ValueError, 'evidence failure'):
            self.submit(fail)
        self.assertEqual(self.factory_calls, 0)

    def test_time_cap_derivation_preserves_every_other_byte(self):
        from derive_time_cap import derive_members
        source = {'agent.yaml': b'unchanged tool schema', 'configs/sampling.yaml': b'unchanged sampling',
                  'eval_config.yaml': b'evaluation:\n  max_tool_calls: 28\n  max_time_minutes: 8\n',
                  'prompts/system.md': b'28 tool calls, 8 minutes\nAt most 28 tool calls and 8 minutes.\n',
                  'DERIVED_FROM.md': b'original lineage\n'}
        for cap in (7, 6, 5):
            derived = derive_members(source, cap)
            self.assertEqual(set(derived), set(source))
            self.assertEqual(derived['agent.yaml'], source['agent.yaml'])
            self.assertEqual(derived['configs/sampling.yaml'], source['configs/sampling.yaml'])
            self.assertEqual(derived['eval_config.yaml'].replace(f': {cap}\n'.encode(), b': 8\n'), source['eval_config.yaml'])
            self.assertEqual(derived['prompts/system.md'].replace(f'{cap} minutes'.encode(), b'8 minutes'), source['prompts/system.md'])
            self.assertTrue(derived['DERIVED_FROM.md'].startswith(source['DERIVED_FROM.md']))
        self.assertEqual(derive_members(source, 8), source)
        self.assertIn(b'8 minutes', source['prompts/system.md'])
        with self.assertRaisesRegex(ValueError, 'Frozen eight-minute'):
            derive_members(dict(source, **{'eval_config.yaml': b'max_time_minutes: 9'}), 7)

    def test_offline_readout_ignores_only_timestamp_and_detects_changed_evidence(self):
        proposal, paths, day, normal = uploader.validate(self.proposal_path, self.authorization, self.root)
        fresh = dict(day, at_utc='new')
        def reader(command, **kwargs):
            Path(command[-1]).write_text(json.dumps(fresh))
        fake_gate = SimpleNamespace(evaluate=lambda *args: normal)
        with patch.object(uploader.subprocess, 'run', side_effect=reader), patch.dict('sys.modules', promotion_gate=fake_gate):
            uploader.offline_recheck(proposal, paths, day, normal, self.root)
            fresh['gate_a_no_freeze'] = False
            with self.assertRaisesRegex(ValueError, 'Recomputed day-A'):
                uploader.offline_recheck(proposal, paths, day, normal, self.root)


if __name__ == '__main__':
    unittest.main()
