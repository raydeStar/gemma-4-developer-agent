import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from prepare_completion import missing_tasks, DAY


class CompletionTests(unittest.TestCase):
    def test_pass_and_valid_failure_never_rescheduled(self):
        report = {'segments': [{'rows': [{'task': 'a', 'outcome': 'PASS'}, {'task': 'b', 'outcome': 'FAIL_TIMEOUT'}]}]}
        self.assertEqual(missing_tasks(report, ['a', 'b', 'c']), ['c'])

    def test_infrastructure_error_blocks_automatic_replacement(self):
        with self.assertRaisesRegex(AssertionError, 'Infrastructure'):
            missing_tasks({'segments': [{'rows': [{'task': 'a', 'outcome': 'ERROR'}]}]}, ['a', 'b'])

    def test_generated_ipython_cells_compile_and_bound_only_missing_task(self):
        plan = json.loads((DAY / 'd-12b/plan.json').read_text())
        tasks = plan['config']['tasks']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            readout = root / 'readout.json'
            readout.write_text(json.dumps({'segments': [{'rows': [{'task': task, 'outcome': 'FAIL'} for task in tasks[:-1]]}], 'paired': {'completed_pairs': 53}}))
            target = root / 'completion'
            subprocess.run([sys.executable, str(Path(__file__).with_name('prepare_completion.py')), '--readout', str(readout), '--output', str(target)], check=True, capture_output=True)
            result = json.loads((target / 'plan.json').read_text())
            self.assertEqual(result['only_missing_tasks'], tasks[-1:])
            self.assertLessEqual(result['budget']['max_estimated_cu'], 10)
            tree = ast.parse((target / 'dataset/launch.py').read_text())
            loop = [n for n in ast.walk(tree) if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'source'][0]
            for source in ast.literal_eval(loop.iter):
                # IPython shell escapes are retained byte-for-byte from the executed source.
                python_only = '\n'.join('pass' if line.startswith('!') else line for line in source.splitlines())
                ast.parse(python_only)
            self.assertEqual(result['members']['v4-editguard-12b-day20261013__agent.yaml'], plan['members']['v4-editguard-12b-day20261013__agent.yaml'])

    def test_extension_is_marked_unapproved_and_keeps_returned_failures(self):
        original = json.loads((DAY / 'd-12b/plan.json').read_text())
        tasks = original['config']['tasks']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / 'readout.json'
            report.write_text(json.dumps({'segments': [{'rows': [{'task': t, 'outcome': 'FAIL_TIMEOUT'} for t in tasks[:-2]]}], 'paired': {'completed_pairs': 52}}))
            command = [sys.executable, str(Path(__file__).with_name('prepare_completion.py')),
                       '--readout', str(report), '--output', str(root / 'proposal'),
                       '--label', 'synthetic-final-proposal', '--execution-minutes', '99',
                       '--hard-cap-minutes', '103', '--cap-cu', '12']
            refused = subprocess.run(command, capture_output=True)
            self.assertNotEqual(refused.returncode, 0)
            self.assertFalse((root / 'proposal').exists())
            subprocess.run(command + ['--await-owner-extension'], check=True, capture_output=True)
            plan = json.loads((root / 'proposal/plan.json').read_text())
            self.assertEqual(plan['state'], 'PREPARED_AWAITING_OWNER_EXTENSION')
            self.assertFalse(plan['authorization']['extension_approved'])
            self.assertEqual(plan['only_missing_tasks'], tasks[-2:])
            self.assertLessEqual(plan['budget']['max_estimated_cu'], 12)
            launch = (root / 'proposal/dataset/launch.py').read_text()
            self.assertIn('time.sleep(103*60)', launch)
            self.assertIn('99*60', launch)
            ast.parse(launch)


if __name__ == '__main__':
    unittest.main()
