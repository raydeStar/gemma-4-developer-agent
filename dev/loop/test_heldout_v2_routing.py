"""CPU source-selection checks; no task contents, graders, or model processes."""
import ast
from pathlib import Path
import unittest
import run_local


class HeldoutV2RoutingTests(unittest.TestCase):
    def tearDown(self):
        run_local.configure_heldout_source('heldout')

    def test_v2_selects_all_release_paths_and_per_task_interpreters(self):
        run_local.configure_heldout_source('heldout-v2')
        root = run_local.ROOT / 'eval/heldout-v2'
        self.assertEqual(run_local.TASK_FILES['heldout'], root / 'tasks.jsonl')
        self.assertEqual(run_local.HELDOUT_ROUTES, root / 'routing.json')
        self.assertEqual(run_local.HELDOUT_RUNTIME_CHECK, root / 'check_runtime.py')
        routes = {'demo_1': {'environment': 'demo_1', 'python': '/env/demo_1/bin/python'},
                  'demo_2': {'environment': 'demo_2', 'python': '/env/demo_2/bin/python'}}
        groups = run_local.task_routes(['demo_1', 'demo_2', 'rich_synthetic'], heldout_routes=routes)
        self.assertEqual(len(groups), 3)
        for iid in routes:
            row = groups['heldout-' + iid]
            self.assertEqual(row['python'], routes[iid]['python'])
            self.assertEqual(row['snapshots'], root / 'snapshots')
            self.assertEqual(row['sandbox'], 'subprocess')
        self.assertEqual(groups['standard']['snapshots'], run_local.ROOT / 'official/competition/snapshots')
        self.assertEqual(groups['standard']['sandbox'], 'docker')

    def test_switch_back_and_unknown_source_fail_closed(self):
        run_local.configure_heldout_source('heldout-v2')
        run_local.configure_heldout_source('heldout')
        self.assertEqual(run_local.TASK_FILES['heldout'], run_local.ROOT / 'eval/heldout/tasks.jsonl')
        with self.assertRaises(ValueError):
            run_local.configure_heldout_source('../different-project')
        self.assertEqual(run_local.HELDOUT_ROUTES, run_local.ROOT / 'eval/heldout/routing.json')

    def test_existing_execution_helpers_remain_unchanged(self):
        before = run_local.ROOT / 'eval/handoff-20261012/heldout-v2/run_local.before-v2-routing.py'
        def functions(path):
            tree = ast.parse(Path(path).read_text(encoding='utf-8'))
            return {n.name: ast.dump(n, include_attributes=False) for n in tree.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name != 'main'}
        old, new = functions(before), functions(Path(run_local.__file__))
        self.assertEqual(old, {k: new[k] for k in old})


if __name__ == '__main__':
    unittest.main()
