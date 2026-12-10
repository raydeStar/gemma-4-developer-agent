"""Real subprocess supervision with synthetic workers; no model or sandbox."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from onpolicy_campaign import run_campaign, schedule


FAKE_WORKER = '''
import json,sys,time,subprocess
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text())
mode=r['route'].get('mode','fail')
if mode=='child':
    child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'])
    (Path(r['destination'])/'child.pid').write_text(str(child.pid))
    time.sleep(60)
if mode=='sleep': time.sleep(60)
if mode=='crash': raise SystemExit(4)
row={'task':r['task']['instance_id'],'attempt':r['attempt'],'identity':r['identity'],
     'outcome':'PASS' if mode=='unproven_pass' else 'FAIL'}
if mode=='wrong_identity': row['identity']={**row['identity'],'model':'wrong'}
p=Path(r['destination'])/'saved';p.mkdir()
(p/'attempt.json').write_text(json.dumps(row))
'''


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.worker = self.directory / 'synthetic_worker.py'
        self.worker.write_text(FAKE_WORKER)
        self.manifest = {'attempts_per_task': 2, 'identity':
            {'model': 'toy', 'bundle_sha256': 'bundle', 'runtime_sha256': 'runtime', 'tools_sha256': 'tools'},
            'roster': [{'instance_id': f'synthetic_{i}', 'repo': 'test/mock_repo',
                        'base_commit': 'test', 'status': 'kept'} for i in range(2)]}
        self.routes = {r['instance_id']: {'python': sys.executable} for r in self.manifest['roster']}

    def run_synthetic(self, **kwargs):
        with patch('onpolicy_campaign.worker_command', side_effect=lambda path, request:
                   [sys.executable, str(self.worker), str(path)]):
            return run_campaign(self.manifest, {}, self.routes, self.directory / 'campaign',
                                max_seconds=kwargs.pop('max_seconds', 10),
                                attempt_seconds=kwargs.pop('attempt_seconds', 5), **kwargs)

    def test_full_schedule_keeps_all_independent_failures_and_refuses_resume(self):
        planned = schedule(self.manifest)
        self.assertEqual([(j['task']['instance_id'], j['attempt']) for j in planned],
                         [('synthetic_0', 1), ('synthetic_1', 1), ('synthetic_0', 2), ('synthetic_1', 2)])
        result = self.run_synthetic(parallel=2)
        self.assertEqual(result['state'], 'COMPLETE')
        self.assertEqual(result['outcomes']['FAIL'], 4)
        self.assertEqual(result['automatic_retries'], 0)
        lines = (self.directory / 'campaign/attempts.jsonl').read_text().splitlines()
        self.assertEqual(len(lines), 4)
        self.assertEqual(len(list((self.directory / 'campaign').glob('*/saved/attempt.json'))), 4)
        with self.assertRaises(FileExistsError):
            self.run_synthetic()

    def test_identity_drift_and_unproven_pass_stop_without_retry(self):
        for mode in ('wrong_identity', 'unproven_pass', 'crash'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                self.directory = Path(directory)
                self.worker = self.directory / 'synthetic_worker.py'
                self.worker.write_text(FAKE_WORKER)
                self.routes['synthetic_0']['mode'] = mode
                result = self.run_synthetic()
                self.assertEqual(result['state'], 'STOPPED')
                self.assertEqual(result['started_attempts'], 1)
                self.assertEqual(result['outcomes']['ERROR'], 1)
                self.assertEqual(result['not_started'], 3)

    def test_deadline_terminates_worker_and_preserves_unstarted_denominator(self):
        self.routes['synthetic_0']['mode'] = 'sleep'
        result = self.run_synthetic(attempt_seconds=0.3)
        self.assertEqual(result['stop_reason'], 'ATTEMPT_PROCESS_DEADLINE')
        self.assertEqual(result['outcomes']['INCOMPLETE'], 1)
        self.assertEqual(result['not_started'], 3)
        self.assertLess(result['wall_seconds'], 5)

    def test_campaign_deadline_cancels_both_parallel_workers(self):
        for route in self.routes.values():
            route['mode'] = 'sleep'
        result = self.run_synthetic(max_seconds=0.3, parallel=2)
        self.assertEqual(result['stop_reason'], 'CAMPAIGN_DEADLINE')
        self.assertEqual(result['outcomes']['INCOMPLETE'], result['started_attempts'])
        self.assertEqual(result['returned_attempts'] + result['not_started'], 4)
        self.assertLess(result['wall_seconds'], 5)

    @unittest.skipUnless(os.name == 'posix' and Path('/proc').exists(), 'Linux process-group check')
    def test_deadline_stops_descendant_processes_too(self):
        self.routes['synthetic_0']['mode'] = 'child'
        result = self.run_synthetic(attempt_seconds=0.5)
        pid_file = next((self.directory / 'campaign').glob('*/child.pid'))
        stat = Path('/proc') / pid_file.read_text() / 'stat'
        if stat.exists():
            self.assertEqual(stat.read_text().split()[2], 'Z', 'Owned descendant must no longer execute')
        self.assertEqual(result['outcomes']['INCOMPLETE'], 1)

    def test_reserved_duplicate_and_unsafe_metadata_rejected_before_launch(self):
        with patch('heldout_exclusions.is_heldout', return_value=True), self.assertRaises(ValueError):
            schedule(self.manifest)
        self.manifest['roster'][1] = self.manifest['roster'][0].copy()
        with self.assertRaises(ValueError):
            schedule(self.manifest)
        self.manifest['roster'][1]['instance_id'] = '../outside'
        with self.assertRaises(ValueError):
            schedule(self.manifest)
        self.assertFalse((self.directory / 'campaign').exists())


if __name__ == '__main__':
    unittest.main()
