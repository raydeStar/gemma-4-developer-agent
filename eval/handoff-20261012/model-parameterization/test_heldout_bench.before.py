"""Synthetic CPU checks for held-out dispatch and preservation of the legacy bench."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'dev/kaggle-bench/dataset'))
import bench_heldout


class BenchTests(unittest.TestCase):
    def test_competition_source_default(self):
        root=Path('/content/kaggle_input')
        expected=root/'competitions/gemma-4-developer-agent'
        self.assertEqual(bench_heldout.data_directory({},root),expected)
        self.assertEqual(bench_heldout.data_directory({'task_source':'competition'},root),expected)
        with self.assertRaises(ValueError):bench_heldout.data_directory({'task_source':'typo'},root)

    def test_per_repository_and_sqlfluff_metadata_routes(self):
        routes={iid:{'repo':repo,'python':f'/content/envs/{env}/bin/python','environment':env}
                for iid,repo,env in [('pydicom_1','pydicom/pydicom','pydicom'),('pydicom_2','pydicom/pydicom','pydicom'),
                                    ('sqlfluff_3','sqlfluff/sqlfluff','sqlfluff_3'),('sqlfluff_4','sqlfluff/sqlfluff','sqlfluff_4')]}
        groups=bench_heldout.interpreter_groups(list(routes),routes)
        self.assertEqual(groups['pydicom']['tasks'],['pydicom_1','pydicom_2'])
        self.assertEqual(len(groups),3)

    def test_legacy_evaluation_functions_unchanged(self):
        before=ast.parse((ROOT/'eval/heldout-colab-20261011/bench_main_gemma.before.py').read_text())
        after=ast.parse((ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text())
        old={n.name:ast.dump(n) for n in before.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        new={n.name:ast.dump(n) for n in after.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        for name in ['metrics','evaluate_one','record','_evaluate_async','_run_parallel','run_sync']:
            self.assertEqual(old[name],new[name],name)

    def test_patch_only_dispatch_precedes_model_import(self):
        source=(ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text()
        self.assertLess(source.index('bench_heldout.patch_worker'),source.index('import torch'))
        self.assertLess(source.index('bench_heldout.patch_worker'),source.index('nvidia-smi'))

    def test_server_configuration_unchanged(self):
        before=ast.parse((ROOT/'eval/heldout-colab-20261011/bench_main_gemma.before.py').read_text())
        after=ast.parse((ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text())
        start=next(i for i,n in enumerate(before.body) if isinstance(n,ast.Assign) and
                   any(isinstance(t,ast.Name) and t.id=='t0' for t in n.targets))
        end=next(i for i,n in enumerate(before.body) if isinstance(n,ast.FunctionDef) and n.name=='metrics')
        current=next(n for n in after.body if isinstance(n,ast.If) and "'_external_server'" in ast.unparse(n.test))
        self.assertEqual([ast.dump(n) for n in before.body[start:end]], [ast.dump(n) for n in current.orelse])


if __name__=='__main__':unittest.main()
