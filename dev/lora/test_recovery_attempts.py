"""Real SQLite concurrency/crash tests using only temporary CPU fixture files."""
from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from recovery_attempts import CampaignLedger, canonical, digest

SHA = 'a' * 64


class AttemptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'campaign'
        self.manifest = {'schema': 1, 'campaign': 'synthetic', 'plan_sha256': SHA,
                         'admission_sha256': 'b' * 64, 'tasks': ['first', 'second'],
                         'teacher_max_calls': 2, 'teacher_cap_usd': '0.10'}
        self.ledger = CampaignLedger.create(self.path, self.manifest)
        self.identity = digest(canonical(self.manifest).encode())

    def claim(self, task='first'):
        return self.ledger.claim_task(task, episode_binding_sha256=SHA)

    def reserve(self, attempt, task='first', amount='0.06'):
        self.ledger.reserve_teacher(task, attempt, request_sha256=SHA,
                                    boundary_sha256=SHA, maximum_usd=amount)

    def finish_first(self, attempt, *, cost=None):
        self.ledger.mark_dispatch('first', attempt, request_sha256=SHA)
        self.ledger.finish_teacher('first', attempt,
            state='TRANSPORT_UNKNOWN' if cost is None else 'RESPONSE_REJECTED',
            receipt_sha256=SHA, actual_usd=cost)
        self.ledger.finish_task('first', attempt, state='ERROR', receipt_sha256=SHA)

    def test_crashed_process_cannot_reclaim_or_resend(self):
        code = (
            'from recovery_attempts import CampaignLedger; import os,sys;'
            'l=CampaignLedger(sys.argv[1],expected_manifest_sha256=sys.argv[2]);'
            "a=l.claim_task('first',episode_binding_sha256='a'*64);"
            "l.reserve_teacher('first',a,request_sha256='a'*64,boundary_sha256='a'*64,maximum_usd='0.06');"
            "l.mark_dispatch('first',a,request_sha256='a'*64);os._exit(7)"
        )
        result = subprocess.run([sys.executable, '-c', code, str(self.path), self.identity],
                                cwd=Path(__file__).parent, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 7, result.stderr)
        reopened = CampaignLedger(self.path, expected_manifest_sha256=self.identity)
        state = reopened.snapshot()
        self.assertEqual(state['effective_nanos'], 60_000_000)
        with self.assertRaises(ValueError):
            reopened.claim_task('first', episode_binding_sha256=SHA)
        with self.assertRaises(sqlite3.IntegrityError):
            reopened.mark_dispatch('first', state['attempts'][0]['attempt'], request_sha256=SHA)
        with self.assertRaises(ValueError):
            reopened.claim_task('second', episode_binding_sha256=SHA)

    def test_concurrent_claim_has_exactly_one_winner(self):
        def work():
            try:
                return CampaignLedger(self.path, expected_manifest_sha256=self.identity).claim_task(
                    'first', episode_binding_sha256=SHA)
            except (ValueError, sqlite3.Error):
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: work(), range(2)))
        self.assertEqual(sum(value is not None for value in results), 1)
        self.assertEqual(len(self.ledger.snapshot()['attempts']), 1)

    def test_unknown_charge_remains_reserved(self):
        attempt = self.claim()
        self.reserve(attempt)
        self.finish_first(attempt)
        second = self.claim('second')
        with self.assertRaises(ValueError):
            self.reserve(second, 'second')
        self.assertEqual(self.ledger.snapshot()['teacher_reservations'], 1)

    def test_known_charge_releases_only_unused_reservation(self):
        attempt = self.claim()
        self.reserve(attempt)
        self.finish_first(attempt, cost='0.02')
        second = self.claim('second')
        self.reserve(second, 'second')
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 80_000_000)

    def test_overcharge_is_retained_and_stops_further_teacher_calls(self):
        attempt = self.claim()
        self.reserve(attempt)
        self.finish_first(attempt, cost='0.07')
        second = self.claim('second')
        with self.assertRaises(ValueError):
            self.reserve(second, 'second', '0.01')
        self.assertTrue(self.ledger.snapshot()['cost_breach'])
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 70_000_000)

    def test_wrong_plan_or_request_or_attempt_rejected(self):
        with self.assertRaises(ValueError):
            CampaignLedger(self.path, expected_manifest_sha256='b' * 64)
        attempt = self.claim()
        self.reserve(attempt)
        with self.assertRaises(ValueError):
            self.ledger.mark_dispatch('first', attempt, request_sha256='b' * 64)
        with self.assertRaises(ValueError):
            self.ledger.mark_dispatch('first', 'wrong', request_sha256=SHA)
        self.assertEqual(self.ledger.snapshot()['teacher_dispatches'], 0)

    def test_prior_terminal_required_and_rows_cannot_be_overwritten(self):
        with self.assertRaises(ValueError):
            self.claim('second')
        attempt = self.claim()
        with self.assertRaises(ValueError):
            self.claim('second')
        self.ledger.finish_task('first', attempt, state='BLOCKED', receipt_sha256=SHA)
        self.claim('second')
        with sqlite3.connect(self.ledger.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('DELETE FROM attempts')

    def test_unknown_billing_cannot_be_zeroed_and_pending_cannot_finish_task(self):
        attempt = self.claim()
        self.reserve(attempt)
        with self.assertRaises(ValueError):
            self.ledger.finish_task('first', attempt, state='ERROR', receipt_sha256=SHA)
        self.ledger.mark_dispatch('first', attempt, request_sha256=SHA)
        with self.assertRaises(ValueError):
            self.ledger.finish_teacher('first', attempt, state='TRANSPORT_UNKNOWN',
                                       actual_usd='0', receipt_sha256=SHA)

    def test_mutating_cached_manifest_cannot_expand_budget_or_reorder(self):
        self.ledger.manifest['tasks'] = ['second', 'first']
        self.ledger.manifest['teacher_cap_usd'] = '9999'
        with self.assertRaises(ValueError):
            self.claim('second')
        attempt = self.claim()
        with self.assertRaises(ValueError):
            self.reserve(attempt, amount='1')

    def test_reopen_missing_database_does_not_create_a_replacement(self):
        self.ledger.path.unlink()
        with self.assertRaises(ValueError):
            CampaignLedger(self.path, expected_manifest_sha256=self.identity)
        self.assertFalse(self.ledger.path.exists())


if __name__ == '__main__':
    unittest.main()
