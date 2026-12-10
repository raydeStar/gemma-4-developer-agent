"""CPU checks for dev/exploratory_upload.py submit, including the owner-approved exact-repeat path (27 Oct).

Run: python -I dev/test_exploratory_upload.py
A fake API stands in for Kaggle: no network, no upload. Packages are built in temporary folders.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'dev'))
import exploratory_upload as eu  # noqa: E402

MEMBERS = {'agent.yaml': b'name: fake\n', 'eval_config.yaml': b'evaluation:\n  max_tool_calls: 28\n'}
YESTERDAY = (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')


def build(folder, tag=''):
    """A fake package; a different tag gives a different archive."""
    folder.mkdir(parents=True)
    members = {n: d + tag.encode() for n, d in MEMBERS.items()}
    with zipfile.ZipFile(folder / 'submission.zip', 'x', zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 10, 14, 0, 0, 0)), data)
    digest = hashlib.sha256((folder / 'submission.zip').read_bytes()).hexdigest()
    meta = {'bundle': 'submissions/fake', 'archive_sha256': digest,
            'members': {n: hashlib.sha256(d).hexdigest() for n, d in members.items()}}
    (folder / 'package.json').write_text(json.dumps(meta))
    return digest


class FakeApi:
    def __init__(self, fail=False):
        self.rows, self.submitted, self.fail = [], [], fail

    def authenticate(self):
        pass

    def competition_submissions(self, competition):
        return list(self.rows)

    def competition_submit(self, path, message, competition, quiet=True):
        self.submitted.append(message)
        if self.fail:
            raise RuntimeError('connection reset')
        ref = str(57700000 + len(self.rows))
        self.rows.insert(0, SimpleNamespace(ref=ref, status='SubmissionStatus.PENDING', public_score='',
                                            error_description='', description=message,
                                            date=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
        return SimpleNamespace(ref=ref, message='Successfully submitted')

    def finish_all_yesterday(self):
        for r in self.rows:
            r.status, r.date = 'SubmissionStatus.COMPLETE', YESTERDAY


def refused(fn, text):
    try:
        fn()
    except SystemExit as e:
        return text in str(e)
    return False


class SubmitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pkg = self.tmp / 'pkg'
        self.digest = build(self.pkg)
        self.api = FakeApi()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def upload(self, repeat=False, api=None, folder=None, digest=None):
        return eu.submit(folder or self.pkg, digest or self.digest, 'test note', api or self.api, repeat=repeat)

    def first_upload(self):
        result = self.upload()
        self.assertTrue(result['accepted_upload_confirmed'])
        self.api.finish_all_yesterday()
        return result

    def test_plain_upload_once(self):
        result = self.upload()
        self.assertTrue(result['accepted_upload_confirmed'])
        self.assertNotIn('repeat', self.api.submitted[0])
        self.assertTrue((self.pkg / 'upload-receipt.json').exists())

    def test_plain_rerun_blocked(self):
        self.first_upload()
        self.assertTrue(refused(self.upload, 'an attempt already exists'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_same_archive_elsewhere_needs_repeat(self):
        self.first_upload()
        other = self.tmp / 'copy'
        shutil.copytree(self.pkg, other, ignore=shutil.ignore_patterns('upload-*'))
        self.assertTrue(refused(lambda: self.upload(folder=other), 'already submitted'))
        self.assertTrue(refused(lambda: self.upload(folder=other, repeat=True), 'needs a confirmed earlier upload'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_repeat_never_uploaded_refused(self):
        self.assertTrue(refused(lambda: self.upload(repeat=True), 'needs a confirmed earlier upload'))
        self.assertEqual(self.api.submitted, [])

    def test_repeat_blocked_while_pending(self):
        self.upload()
        for r in self.api.rows:
            r.date = YESTERDAY
        self.assertTrue(refused(lambda: self.upload(repeat=True), 'pending submission'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_repeat_blocked_same_utc_day(self):
        self.upload()
        for r in self.api.rows:
            r.status = 'SubmissionStatus.COMPLETE'
        self.assertTrue(refused(lambda: self.upload(repeat=True), 'already made today'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_repeats_numbered_and_recorded(self):
        first = self.first_upload()
        r1 = self.upload(repeat=True)
        self.assertTrue(r1['accepted_upload_confirmed'])
        self.assertEqual(r1['exact_repeat'], 1)
        ref0 = first['upload_response']['ref']
        self.assertIn(f'exact repeat 1 of {ref0}', self.api.submitted[1])
        att = json.loads((self.pkg / 'upload-attempt-repeat1.json').read_text())
        self.assertEqual(att['members'], json.loads((self.pkg / 'package.json').read_text())['members'])
        self.assertEqual(att['earlier_refs'], [ref0])
        self.api.finish_all_yesterday()
        r2 = self.upload(repeat=True)
        self.assertEqual(r2['exact_repeat'], 2)
        self.assertIn(f'exact repeat 2 of {ref0}', self.api.submitted[2])
        self.assertTrue((self.pkg / 'upload-receipt-repeat2.json').exists())

    def test_repeat_wrong_hash_refused_before_api(self):
        self.first_upload()
        self.assertTrue(refused(lambda: self.upload(repeat=True, digest='0' * 64), 'hash differs'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_repeat_changed_members_refused(self):
        self.first_upload()
        meta = json.loads((self.pkg / 'package.json').read_text())
        meta['members']['agent.yaml'] = '0' * 64
        (self.pkg / 'package.json').write_text(json.dumps(meta))
        self.assertTrue(refused(lambda: self.upload(repeat=True), 'members differ'))
        self.assertEqual(len(self.api.submitted), 1)

    def test_uncertain_repeat_blocks_further_repeats(self):
        self.first_upload()
        self.api.fail = True
        r1 = self.upload(repeat=True)
        self.assertFalse(r1['accepted_upload_confirmed'])
        self.assertIn('exception', r1)
        self.api.fail = False
        self.assertTrue(refused(lambda: self.upload(repeat=True), 'no confirmed receipt'))
        self.assertEqual(len(self.api.submitted), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
