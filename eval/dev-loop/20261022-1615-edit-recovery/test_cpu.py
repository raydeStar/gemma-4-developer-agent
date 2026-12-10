import copy
import json
import subprocess
import sys
import time
import tempfile
import unittest
from common import OUT, ROOT, PRIOR, load, save, sha
sys.path.insert(0, str(ROOT / 'tools'))
from trace_edit_detector import detect_edits, mutation_kind
from recovery_proxy import intervene, SUMMARY
from strict_proxy import Gate
from diagnostic import FIX, CHECK
from prepare import SOURCE


def trace_for(command, **observation):
    return {'steps': [{'tool_calls': [{'function_name': 'run_command', 'arguments': {'command': command}}],
                       'observation': {'content': {'status': 'ok', 'exit_code': 0, **observation}}}]}


class DetectorTests(unittest.TestCase):
    def test_writes_and_nonwrites(self):
        for expression in ["f.writelines(lines)", "f.write(s)", "p.write_text(s)", "p.write_bytes(b)"]:
            self.assertEqual(detect_edits(trace_for('python3 -c "' + expression + '"'))['first_edit_call'], 1)
        for command in ["python3 -c 'print(\"f.writelines(lines)\")'", "grep -n writelines notes.py", "echo 'p.write_text(x)'", "python3 -c 'print(1)'", "python3 -c 'f.writelines('"]:
            self.assertIsNone(detect_edits(trace_for(command))['first_edit_call'])

    def test_rejected_failed_and_ambiguous(self):
        for extra in [{'exit_code': 2}, {'status': 'error'}, {'error_type': 'BudgetExceeded'}, {'error': 'failed'}]:
            self.assertIsNone(detect_edits(trace_for('python3 -c "f.writelines(s)"', **extra))['first_edit_call'])
        trace = trace_for('python3 -c "f.writelines(s)"')
        trace['steps'][0]['tool_calls'] *= 2
        self.assertIsNone(detect_edits(trace)['first_edit_call'])

    def test_structured_tools(self):
        self.assertEqual(mutation_kind('edit_file', {}), 'edit_file')
        self.assertEqual(mutation_kind('write_file', {}), 'write_file')
        self.assertEqual(detect_edits(trace_for(FIX))['first_edit_call'], 1)

    def test_existing_trace_regression(self):
        folder = PRIOR / 'local-screen/3-werkzeug_2692-candidate/episode'
        source = folder / 'trace.json'
        self.assertEqual(sha(source), '2987555dd13f44a06a6c2e2076eabbe75286272578b928065ba3d0a697f526fa')
        new = detect_edits(load(source))
        self.assertEqual(new['first_edit_call'], 29)
        self.assertEqual(new['edit_events'][-1]['kind'], 'python.writelines')
        self.assertIsNone(detect_edits(load(PRIOR / 'local-screen/4-werkzeug_2692-control/episode/trace.json'))['first_edit_call'])


class FixtureTests(unittest.TestCase):
    def test_context_intervention(self):
        request = {'messages': [{'role': 'tool', 'tool_call_id': 'seed-1', 'content': 'exact initial source'},
                                {'role': 'tool', 'tool_call_id': 'new-read', 'content': 'new read must survive'}]}
        before = copy.deepcopy(request)
        self.assertEqual(intervene(request, 'retained'), before)
        changed = intervene(request, 'summary')
        self.assertEqual(json.loads(changed['messages'][0]['content']), SUMMARY)
        self.assertEqual(changed['messages'][1], before['messages'][1])
        self.assertEqual(request, before)
        with self.assertRaises(AssertionError):
            intervene({'messages': []}, 'summary')

    def test_cap_deadline_no_retry(self):
        gate = Gate(0, 8, time.time() + 60, 'local')
        for _ in range(8):
            gate.reserve({'max_tokens': 8192})
        with self.assertRaises(RuntimeError):
            gate.reserve({'max_tokens': 8192})
        self.assertEqual(gate.calls, 8)
        gate = Gate(0, 8, time.time() - 1, 'local')
        with self.assertRaises(RuntimeError):
            gate.reserve({'max_tokens': 8192})
        gate = Gate(0, 8, time.time() + 60, 'local')
        gate.failed = 'STOP_NO_RETRY'
        with self.assertRaises(RuntimeError):
            gate.reserve({'max_tokens': 8192})

    def test_shell_syntax(self):
        for command in [FIX, CHECK]:
            result = subprocess.run(['bash', '--noprofile', '--norc', '-n'], input=command, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_generated_source_not_only_shell_syntax(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / 'notes.py'
            source.write_text(SOURCE)
            for command in [FIX, CHECK]:
                result = subprocess.run(['bash', '--noprofile', '--norc'], input=command, cwd=td, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            compile(source.read_text(), 'notes.py', 'exec')


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    save(OUT / 'cpu-unit-results-v2.json', {'ready': result.wasSuccessful(), 'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors), 'inference_calls': 0})
    raise SystemExit(0 if result.wasSuccessful() else 1)
