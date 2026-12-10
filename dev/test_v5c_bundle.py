"""CPU checks for v5c-heredit: official compile, parser safety, and the heredoc editor in a src-layout repo.

Run in the qualified harness venv (WSL): .venv-harness-0213live-20261011/bin/python dev/test_v5c_bundle.py
No model calls and no network.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'dev'))
import check_parser_safety  # noqa: E402

V5A, V5C = ROOT / 'submissions/v5a-guardplus', ROOT / 'submissions/v5c-heredit'
EDITOR = V5C / 'skills/g4-edit/scripts/g4edit.py'


def git(repo, *args):
    subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True)


class V5cTests(unittest.TestCase):
    def test_parser_safe(self):
        for bundle in (V5A, V5C):
            self.assertEqual(check_parser_safety.findings(bundle), [], bundle.name)

    def test_official_compile_and_tool_surface(self):
        os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
        try:
            from adk_submission import ModelRegistry, compile_submission
            from google.adk.models.lite_llm import LiteLlm
            from swegemma.config import build_submission_limits
            from swegemma.tools import create_tools
        except ImportError as error:
            self.skipTest(f'harness not installed here: {error}')
        limits, generation = build_submission_limits()
        registry = ModelRegistry()
        alias = 'gemma-4-31b-it-qat-w4a16-ct'
        registry.register(alias, LiteLlm(model='openai/' + alias, api_base='http://127.0.0.1:1/v1', api_key='unused'))
        surfaces = {}
        for bundle in (V5A, V5C):
            agent = compile_submission(bundle, create_tools(SimpleNamespace()), registry,
                                       limits=limits, generation_constraints=generation)
            surfaces[bundle.name] = [getattr(t, 'name', type(t).__name__) for t in agent.tools]
            self.assertIn('36 tool calls, 8 minutes', agent.instruction)
        self.assertNotIn('edit_file', surfaces['v5c-heredit'])
        self.assertNotIn('write_file', surfaces['v5c-heredit'])
        self.assertIn('SkillToolset', surfaces['v5c-heredit'])
        print(surfaces)

    def test_heredoc_edit_check_and_underscore_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, tools = Path(tmp) / 'workspace', Path(tmp) / 'tmp'
            (repo / 'src/pkg').mkdir(parents=True)
            (repo / 'test').mkdir()
            tools.mkdir()
            (repo / 'src/pkg/mod.py').write_text('def double(x):\n    return x + x + 1\n')
            (repo / 'test/mod_test.py').write_text('from pkg.mod import double\n\ndef test_double():\n'
                                                   '    assert double(3) == 6\n')
            git(repo, 'init', '-q')
            git(repo, '-c', 'user.email=a@b', '-c', 'user.name=t', 'add', '.')
            git(repo, '-c', 'user.email=a@b', '-c', 'user.name=t', 'commit', '-qm', 'base')
            shutil.copy(EDITOR, tools / 'g4edit.py')
            env = {**os.environ, 'TMPDIR': str(tools)}
            sh = lambda cmd: subprocess.run(['bash', '-c', cmd], cwd=repo, env=env, capture_output=True, text=True)
            edit = sh(f"python3 {tools}/g4edit.py src/pkg/mod.py <<'EDIT'\n<<<<<<< SEARCH\n    return x + x + 1\n"
                      "=======\n    return x + x\n>>>>>>> REPLACE\nEDIT")
            self.assertTrue(edit.stdout.startswith('APPLIED'), edit.stdout + edit.stderr)
            bad = sh(f"python3 {tools}/g4edit.py src/pkg/mod.py <<'EDIT'\n<<<<<<< SEARCH\n    return x + x\n"
                     "=======\n    return (x + x\n>>>>>>> REPLACE\nEDIT")
            self.assertIn('SYNTAX_ERROR', bad.stdout)
            self.assertEqual((repo / 'src/pkg/mod.py').read_text(), 'def double(x):\n    return x + x\n')
            (repo / 'test/mod_test.py').write_text('# tampered\n')
            (repo / 'check_issue.py').write_text('assert True\n')
            check = sh(f'python3 {tools}/g4edit.py --check')
            self.assertIn('restored 1 test file', check.stdout)
            self.assertIn('test/mod_test.py', check.stdout.split('Closest existing tests')[1])
            self.assertFalse((repo / 'check_issue.py').exists())
            self.assertIn('return x + x', check.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
