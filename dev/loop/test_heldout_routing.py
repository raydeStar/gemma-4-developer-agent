"""CPU-only routing and data-leak guards. No task text, Docker, or model services."""
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import run_local
sys.path.insert(0, str(ROOT / 'dev/lora'))
import heldout_exclusions
import sanitize_sft


class HeldoutRoutingTests(unittest.TestCase):
    def test_existing_routes_unchanged(self):
        for harness, python in run_local.WSL_PYTHON.items():
            groups = run_local.task_routes(['fastapi_synthetic', 'rich_synthetic'], harness, heldout_routes={})
            self.assertEqual(set(groups), {'fastapi', 'standard'})
            for group in groups.values():
                self.assertEqual(group['python'], python)
                self.assertEqual(group['sandbox'], 'docker')
                self.assertEqual(group['snapshots'], ROOT / 'official/competition/snapshots')

    def test_mixed_sources_and_repository_interpreters(self):
        routes = {'pydicom_1': {'python': '/env/pydicom/bin/python'},
                  'astroid_2': {'python': '/env/astroid/bin/python'},
                  'sqlfluff_3': {'python': '/env/sqlfluff_3/bin/python', 'environment': 'sqlfluff_3'}}
        groups = run_local.task_routes(['pydicom_1', 'astroid_2', 'sqlfluff_3', 'rich_synthetic'], heldout_routes=routes)
        self.assertEqual(len(groups), 4)
        for key, group in groups.items():
            if key.startswith('heldout-'):
                self.assertEqual(group['group'], 'heldout')
                self.assertEqual(group['sandbox'], 'subprocess')
                self.assertEqual(group['snapshots'], ROOT / 'eval/heldout/snapshots')
                self.assertEqual(group['python'], routes[group['tasks'][0]]['python'])
        self.assertEqual(groups['standard']['sandbox'], 'docker')

    def test_old_harness_rejected_for_heldout(self):
        with self.assertRaises(ValueError):
            run_local.task_routes(['pydicom_1'], '0211', heldout_routes={'pydicom_1': {'python': '/p'}})

    def test_training_aliases_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'exclusions.json'
            path.write_text(json.dumps({'instance_ids': ['demo_7'], 'source_instance_ids': ['org__demo-7']}))
            with patch.object(heldout_exclusions, 'EXCLUSIONS', path):
                heldout_exclusions.excluded_ids.cache_clear()
                for key in ['task', 'instance_id', 'source_instance_id']:
                    for iid in ['demo_7', 'org__demo-7']:
                        self.assertTrue(heldout_exclusions.is_heldout({key: iid}))
                        self.assertEqual(sanitize_sft.sanitize({key: iid}, {}), (None, 'reserved heldout task'))
                self.assertFalse(heldout_exclusions.is_heldout({'task': 'demo_8'}))
                path.unlink()
                heldout_exclusions.excluded_ids.cache_clear()
                with self.assertRaises(FileNotFoundError):
                    heldout_exclusions.is_heldout({'task': 'demo_8'})
        heldout_exclusions.excluded_ids.cache_clear()

    def test_selection_cli_excludes_both_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            source, prefix = directory/'clean.jsonl', directory/'selected'
            rows = [{'task': task, 'run': 'synthetic', 'messages': [], 'tool_calls': 1}
                    for task in ['pydicom_1256', 'pydicom__pydicom-1256', 'safe_synthetic']]
            source.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            subprocess.run([sys.executable, str(ROOT/'dev/lora/select_sft.py'), '--clean', str(source),
                            '--include-unjudged', '--out-prefix', str(prefix)], check=True, capture_output=True)
            kept = [json.loads(line)['task'] for line in Path(str(prefix)+'_train.jsonl').read_text().splitlines()]
            self.assertEqual(kept, ['safe_synthetic'])
            manifest = json.loads(Path(str(prefix)+'_manifest.json').read_text())
            self.assertEqual(manifest['excluded']['reserved heldout task'], 2)


if __name__ == '__main__':
    unittest.main()
