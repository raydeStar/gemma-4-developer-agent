"""CPU-only model selection checks without importing the serving stack."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
tree = ast.parse((ROOT / 'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text())
function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'resolve_model')
namespace = {'Path': Path}
exec(compile(ast.Module(body=[function], type_ignores=[]), '<resolve_model>', 'exec'), namespace)
resolve_model = namespace['resolve_model']


class ModelConfigTests(unittest.TestCase):
    def test_default_preserves_31b_and_explicit_scheduling_flags(self):
        config = {'vllm_extra_args': ['--no-async-scheduling']}
        path, args = resolve_model(config, Path('/input'))
        self.assertEqual(path.as_posix(), '/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2')
        self.assertEqual(args, ['--no-async-scheduling'])
        self.assertIsNot(args, config['vllm_extra_args'])

    def test_12b_uses_staff_required_architecture_mapping(self):
        handle = 'google/gemma-4/other/gemma-4-12b-it-qat-w4a16-ct/2'
        path, args = resolve_model({'model_handle': handle}, Path('/input'))
        self.assertEqual(path, Path('/input/models') / handle)
        self.assertEqual(args, ['--hf-overrides', '{"architectures": ["Gemma4ForCausalLM"], "model_type": "gemma4"}'])
        child_path, child_args = resolve_model({'model_handle': handle, 'vllm_extra_args': args,
                                                '_external_server': {'base_url': 'http://127.0.0.1:8000'}}, Path('/input'))
        self.assertEqual((child_path, child_args), (path, args))
        for duplicate in ['--hf-overrides', '--hf-overrides={}']:
            with self.assertRaises(ValueError): resolve_model({'model_handle': handle, 'vllm_extra_args': [duplicate]}, Path('/input'))

    def test_unknown_or_unpinned_model_is_rejected(self):
        for handle in ['../../other', 'google/gemma-4/other/gemma-4-12b-it-qat-w4a16-ct/3']:
            with self.assertRaises(ValueError): resolve_model({'model_handle': handle}, Path('/input'))


if __name__ == '__main__': unittest.main()
