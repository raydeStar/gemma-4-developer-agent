"""Control evidence gates and one real synthetic official-verifier round trip."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import onpolicy_remote_controls as controls


class RemoteControlTests(unittest.TestCase):
    def evidence(self, root):
        for repetition in (1, 2):
            folder = root / f'repeat-{repetition}'; folder.mkdir()
            rows = []
            for arm in ('gold', 'empty'):
                dest = folder / 'toy_1' / arm; dest.mkdir(parents=True)
                failure = '<failure/>' if arm == 'empty' else ''
                (dest / 'junit.xml').write_text(f'<testsuites><testsuite><testcase>{failure}</testcase></testsuite></testsuites>')
                rows.append({'task': 'toy_1', 'bundle': arm, 'resolved': arm == 'gold',
                             'test_exit_code': 0 if arm == 'gold' else 1, 'wall_seconds': 1})
            (folder / 'summary.json').write_text(json.dumps({'runs': rows}))

    def test_four_real_test_results_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); self.evidence(root)
            self.assertTrue(controls.audit_task(root, 'toy_1')['PASS'])
            (root / 'repeat-2/toy_1/empty/junit.xml').unlink()
            self.assertFalse(controls.audit_task(root, 'toy_1')['PASS'])

    def test_collection_errors_skips_and_missing_assertions_rejected(self):
        for xml in ('<testcase><error/></testcase>', '<testcase><skipped/></testcase>', '<testcase/>', ''):
            with self.subTest(xml=xml), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); self.evidence(root)
                (root / 'repeat-1/toy_1/empty/junit.xml').write_text(f'<testsuites><testsuite>{xml}</testsuite></testsuites>')
                self.assertFalse(controls.audit_task(root, 'toy_1')['PASS'])

    @unittest.skipUnless(os.name == 'posix' and sys.version_info[:2] == (3, 12), 'Linux Python 3.12 integration')
    def test_real_offline_official_verifier_runs_four_synthetic_controls(self):
        if importlib.util.find_spec('swegemma') is None:
            self.skipTest('Official verifier unavailable')
        if subprocess.run(['unshare', '-Urn', 'true'], capture_output=True).returncode:
            self.skipTest('Network namespace unavailable')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); data = root / 'data'; data.mkdir()
            source = root / 'source'; source.mkdir(); (source / 'toy.py').write_text('VALUE = 0\n')
            (data / 'snapshots').mkdir()
            snapshot = data / 'snapshots/toy_1.tgz'
            with tarfile.open(snapshot, 'w:gz') as archive:
                archive.add(source / 'toy.py', arcname='toy.py')
            gold = 'diff --git a/toy.py b/toy.py\n--- a/toy.py\n+++ b/toy.py\n@@ -1 +1 @@\n-VALUE = 0\n+VALUE = 1\n'
            test_patch = ('diff --git a/test_synthetic.py b/test_synthetic.py\nnew file mode 100644\n'
                          '--- /dev/null\n+++ b/test_synthetic.py\n@@ -0,0 +1,3 @@\n'
                          '+from toy import VALUE\n+def test_value():\n+    assert VALUE == 1\n')
            task = {'instance_id': 'toy_1', 'repo': 'test/mock_repo', 'base_commit': '123456',
                    'problem_statement': 'Synthetic control pipeline check', 'patch': gold,
                    'test_patch': test_patch, 'test_files': ['test_synthetic.py']}
            tasks = data / 'task.jsonl'; tasks.write_text(json.dumps(task) + '\n')
            row = {k: task[k] for k in ('instance_id', 'repo', 'base_commit')}
            row.update(status='kept', tasks_path='task.jsonl', tasks_sha256=controls.sha(tasks),
                       snapshot_path='snapshots/toy_1.tgz', snapshot_sha256=controls.sha(snapshot))
            manifest = {'roster': [row]}; (data / 'manifest.json').write_text(json.dumps(manifest))
            bench = Path(__file__).resolve().parents[2] / 'dev/kaggle-bench/dataset/bench_heldout.py'
            routes = root / 'routes.json'
            routes.write_text(json.dumps({'pool_manifest_sha256': controls.sha(data / 'manifest.json'),
                'bench_module_sha256': controls.sha(bench), 'routes': {'toy_1': {
                    'python': sys.executable, 'environment_root': sys.prefix}}}))
            output = root / 'output'
            with patch.object(controls, 'inspect_pool', return_value=(manifest, {})):
                report = controls.run(data, routes, bench, output, max_seconds=120, parallel=1)
            if not report['PASS']:
                log = (output / 'toy_1/console.log').read_text()
                self.fail(json.dumps(report) + '\n' + log[-5000:])
            self.assertEqual(len(report['results'][0]['details']), 4)
            self.assertTrue(report['network_isolation'])
            self.assertFalse(report['generation_admission'])


if __name__ == '__main__':
    unittest.main()
