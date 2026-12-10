"""CPU checks for dev/upload_queue.py (27 Oct). Fake API, temporary packages and queue: no network, no upload.

Run: python -I dev/test_upload_queue.py
"""
from datetime import datetime, timedelta, timezone
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'dev'))
import exploratory_upload as eu  # noqa: E402
import upload_queue as uq  # noqa: E402
from test_exploratory_upload import FakeApi, YESTERDAY, build  # noqa: E402


def row(ref, status, score='', error=''):
    return SimpleNamespace(ref=ref, status=status, public_score=score, error_description=error,
                           description=f'rule row {ref}', date=YESTERDAY)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.api = FakeApi()
        self.sha = {}
        for name in ('lead-a', 'lead-b', 'cand'):
            self.sha[name] = build(self.tmp / name, tag=f'# {name}\n')
        for name in ('lead-a', 'lead-b'):  # leaders have one confirmed earlier upload, as in the real folders
            with contextlib.redirect_stdout(io.StringIO()):
                eu.submit(self.tmp / name, self.sha[name], 'first', self.api)
            self.api.finish_all_yesterday()
        self.queue, self.ledger = self.tmp / 'queue.json', self.tmp / 'ledger.jsonl'
        self.q = {'stop_uploads_after_utc': (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
                  'leader_rule': {'ref': '999', 'if_scored': 'lead-a', 'otherwise': 'lead-b'}, 'leader': None,
                  'candidates': [],
                  'archives': {n: {'folder': n, 'sha256': self.sha[n], 'approved': 'owner OK', 'note': 'n'}
                               for n in self.sha}}
        self.write()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self):
        self.queue.write_text(json.dumps(self.q))

    def step(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return uq.step(self.api, self.queue, self.ledger, self.tmp)

    def uploads(self):
        return len(self.api.submitted) - 2  # minus the two setup uploads

    def test_waits_while_rule_ref_pending(self):
        self.api.rows.insert(0, row('999', 'SubmissionStatus.PENDING'))
        self.assertEqual(self.step()[0], 'wait')
        self.assertEqual(self.uploads(), 0)

    def test_scored_rule_ref_makes_leader_a_and_repeats_it(self):
        self.api.rows.insert(0, row('999', 'SubmissionStatus.COMPLETE', score='0.17'))
        state, detail = self.step()
        self.assertEqual(state, 'uploaded')
        self.assertIn('lead-a (leader exact repeat)', detail)
        self.assertIn('exact repeat 1', self.api.submitted[-1])
        self.assertEqual(json.loads(self.queue.read_text())['leader'], 'lead-a')

    def test_timed_out_rule_ref_makes_leader_b(self):
        self.api.rows.insert(0, row('999', 'SubmissionStatus.COMPLETE', error='exceeded the allowed runtime'))
        state, detail = self.step()
        self.assertEqual(state, 'uploaded')
        self.assertIn('lead-b', detail)

    def test_one_upload_per_utc_day_then_next_day_again(self):
        self.q['leader'] = 'lead-a'
        self.write()
        self.assertEqual(self.step()[0], 'uploaded')
        for r in self.api.rows:
            r.status = 'SubmissionStatus.COMPLETE'
        self.assertEqual(self.step(), ('wait', "today's (UTC) slot is used"))
        self.api.finish_all_yesterday()
        state, detail = self.step()
        self.assertEqual(state, 'uploaded')
        self.assertIn('exact repeat 2', self.api.submitted[-1])
        self.assertEqual(self.uploads(), 2)

    def candidate(self, ratio=0.93, readout='screen/readout.json'):
        (self.tmp / 'screen').mkdir(exist_ok=True)
        (self.tmp / 'screen/readout.json').write_text('{}')
        self.q['leader'] = 'lead-a'
        self.q['candidates'] = [{'archive': 'cand',
                                 'wall_evidence': {'readout': readout, 'duration_ratio_vs_v2': ratio}}]
        self.write()

    def test_candidate_goes_first_then_leader(self):
        self.candidate()
        state, detail = self.step()
        self.assertIn('cand (candidate first run)', detail)
        self.assertNotIn('repeat', self.api.submitted[-1])
        self.assertTrue(json.loads(self.queue.read_text())['candidates'][0]['uploaded_ref'])
        self.api.finish_all_yesterday()
        self.assertIn('lead-a (leader exact repeat)', self.step()[1])

    def assert_held_for_leader(self, reason):
        state, detail = self.step()
        self.assertEqual(state, 'uploaded')
        self.assertIn('lead-a (leader exact repeat)', detail)
        self.assertIn('cand held, wall gate', detail)
        self.assertIn(reason, detail)
        self.assertEqual(self.uploads(), 1)
        self.assertIn('exact repeat 1', self.api.submitted[-1])
        self.assertNotIn('uploaded_ref', json.loads(self.queue.read_text())['candidates'][0])
        events = [json.loads(line) for line in self.ledger.read_text().splitlines()]
        self.assertEqual([e['event'] for e in events], ['held', 'uploaded'])
        self.assertEqual((events[0]['archive'], events[1]['archive']), ('cand', 'lead-a'))

    def test_candidate_without_wall_evidence_held(self):
        self.candidate()
        del self.q['candidates'][0]['wall_evidence']
        self.write()
        self.assert_held_for_leader('no wall_evidence readout')

    def test_candidate_with_missing_readout_held(self):
        self.candidate(readout='screen/not-there.json')
        self.assert_held_for_leader('no wall_evidence readout')

    def test_candidate_over_wall_line_held(self):
        self.candidate(ratio=0.979)  # c32-lean's screen: -2.1% time, then a hosted timeout
        self.assert_held_for_leader('over the 0.95 wall line')

    def test_candidate_with_bad_ratio_held(self):
        self.candidate(ratio='fast')
        self.assert_held_for_leader('no valid duration_ratio_vs_v2')
        for bad in (True, float('nan'), 0, -0.9, None):
            with self.subTest(ratio=bad):
                c = {'archive': 'cand', 'wall_evidence': {'readout': 'screen/readout.json', 'duration_ratio_vs_v2': bad}}
                self.assertIn('no valid duration_ratio_vs_v2', uq.wall_problem(c, self.tmp))

    def test_held_candidate_waits_for_unresolved_leader(self):
        self.candidate(ratio=0.979)
        self.q['leader'] = None  # rule ref 999 is not in the listing yet
        self.write()
        self.assertEqual(self.step(), ('wait', 'leader not resolved yet'))
        self.assertEqual(self.uploads(), 0)
        self.assertFalse(self.ledger.exists())

    def test_candidate_on_wall_line_uploads(self):
        self.candidate(ratio=0.95)
        self.assertEqual(self.step()[0], 'uploaded')

    def test_owner_exception_lets_an_over_line_candidate_upload(self):
        self.candidate(ratio=0.993)  # v2-reads60's screens, 9 Nov: the owner named the archive knowing it is over the line
        self.q['candidates'][0]['owner_wall_exception'] = 'Owner, 9 Nov: "Yes, upload reads60"'
        self.write()
        state, detail = self.step()
        self.assertEqual(state, 'uploaded')
        self.assertIn('cand (candidate first run)', detail)
        self.assertNotIn('held', detail)
        self.api.finish_all_yesterday()
        self.assertIn('lead-a (leader exact repeat)', self.step()[1])  # one run only; the leader keeps later slots

    def test_owner_exception_needs_words_and_does_not_waive_the_evidence(self):
        self.candidate(ratio=0.993)
        evidence = {'readout': 'screen/readout.json', 'duration_ratio_vs_v2': 0.993}
        for blank in ('', '   ', True, None, 1):
            with self.subTest(exception=blank):
                c = {'archive': 'cand', 'owner_wall_exception': blank, 'wall_evidence': evidence}
                self.assertIn('over the 0.95 wall line', uq.wall_problem(c, self.tmp))
        said = 'Owner: "Yes"'
        c = {'archive': 'cand', 'owner_wall_exception': said, 'wall_evidence': dict(evidence, readout='screen/not-there.json')}
        self.assertIn('no wall_evidence readout', uq.wall_problem(c, self.tmp))
        c = {'archive': 'cand', 'owner_wall_exception': said, 'wall_evidence': dict(evidence, duration_ratio_vs_v2='fast')}
        self.assertIn('no valid duration_ratio_vs_v2', uq.wall_problem(c, self.tmp))
        c = {'archive': 'cand', 'owner_wall_exception': said}
        self.assertIn('no wall_evidence readout', uq.wall_problem(c, self.tmp))

    def test_leader_repeat_needs_no_wall_evidence(self):
        self.q['leader'] = 'lead-a'
        self.write()
        self.assertEqual(self.step()[0], 'uploaded')

    def test_unapproved_archive_refused(self):
        self.q['leader'] = 'lead-a'
        self.q['archives']['lead-a']['approved'] = ''
        self.write()
        self.assertEqual(self.step()[0], 'refused')
        self.assertEqual(self.uploads(), 0)

    def test_stop_date(self):
        self.q['stop_uploads_after_utc'] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        self.write()
        self.assertEqual(self.step()[0], 'stopped')
        self.assertEqual(self.uploads(), 0)

    def test_unconfirmed_upload_reported_and_blocks_next(self):
        self.q['leader'] = 'lead-a'
        self.write()
        self.api.fail = True
        self.assertEqual(self.step()[0], 'unconfirmed')
        self.api.fail = False
        self.assertEqual(self.step()[0], 'refused')
        events = [json.loads(line)['event'] for line in self.ledger.read_text().splitlines()]
        self.assertEqual(events, ['unconfirmed', 'refused'])

    def test_listing_failure_waits(self):
        def boom(competition):
            raise ConnectionError('offline')
        self.api.competition_submissions = boom
        self.assertEqual(self.step(), ('wait', 'listing failed: ConnectionError'))

    def test_real_queue_file_is_consistent(self):
        q = json.loads(uq.QUEUE.read_text())
        datetime.fromisoformat(q['stop_uploads_after_utc'])
        for name in (q['leader_rule']['if_scored'], q['leader_rule']['otherwise']):
            a = q['archives'][name]
            meta = json.loads((ROOT / a['folder'] / 'package.json').read_text())
            self.assertEqual(meta['archive_sha256'], a['sha256'])
            self.assertTrue(a['approved'] and a['note'])
            self.assertLess(len(f"exploratory x | exact repeat 99 of 57711443 | {a['note']} | archive {a['sha256']}"), 500)
        if q.get('leader'):  # the current leader, repeated on every free slot
            a = q['archives'][q['leader']]
            meta = json.loads((ROOT / a['folder'] / 'package.json').read_text())
            self.assertEqual(meta['archive_sha256'], a['sha256'])
            self.assertTrue(a['approved'] and a['note'])
            self.assertIn(a['sha256'][:8], a['approved'])  # the owner's approval names this archive
            self.assertEqual(q['leader_changes'][-1]['to'], q['leader'])  # the last recorded change names it
            label = Path(meta['bundle'].replace(chr(92), '/')).name
            self.assertLess(len(f"exploratory {label} | exact repeat 99 of 57711443 | {a['note']} | archive {a['sha256']}"), 500)
            earlier = uq.eu.earlier_uploads(ROOT / a['folder'])  # a repeat needs a confirmed first upload of this archive
            self.assertTrue(earlier and all(r['archive_sha256'] == a['sha256'] for r in earlier))
        for c in q.get('candidates', []):
            a = q['archives'][c['archive']]
            meta = json.loads((ROOT / a['folder'] / 'package.json').read_text())
            self.assertEqual(meta['archive_sha256'], a['sha256'])
            self.assertTrue(a['approved'] and a['note'])
            self.assertIn(a['sha256'][:8], a['approved'])  # the owner's approval names this archive
            # the first-run description must keep the whole digest: the uploader reconciles on it
            self.assertLess(len(f"exploratory {Path(meta['bundle'].replace(chr(92), '/')).name} | {a['note']} | archive {a['sha256']}"), 500)
            if not c.get('uploaded_ref'):
                self.assertIsNone(uq.wall_problem(c), c['archive'])
            if c.get('owner_wall_exception'):
                self.assertIn(a['sha256'][:8], c['owner_wall_exception'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
