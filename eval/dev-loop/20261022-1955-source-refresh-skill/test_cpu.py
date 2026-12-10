"""CPU contracts for the supported source-refresh skill."""
from cpu_guard import install
install()
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from common import OUT, ROOT, load, save, members
from source_refresh import refresh, encode, LIMIT
from long_proxy import charge_tools


class Contracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='refresh-unit-')
        self.root = Path(self.temp.name)/'repo'; self.root.mkdir()
        self.path = self.root/'sample.py'
        self.path.write_text('def f():\n    return 1\n', encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_range_preserves_crlf_unicode_and_terminal_newline(self):
        text = '# snowman: \u2603\r\ndef f():\r\n    return 1\r\n'
        self.path.write_bytes(text.encode())
        entry = refresh(self.root, ['sample.py:2:3'])['entries'][0]
        self.assertEqual(entry['text'], 'def f():\r\n    return 1\r\n')
        self.assertEqual(entry['sha256'], hashlib.sha256(entry['text'].encode()).hexdigest())

    def test_decorated_nested_async_symbols_are_complete(self):
        text = '@decorate(\n    True\n)\ndef outer():\n    async def inner():\n        return 2\n    return inner\n'
        self.path.write_text(text)
        entries = refresh(self.root, ['sample.py::outer', 'sample.py::outer.inner'])['entries']
        self.assertEqual(entries[0]['text'], text)
        self.assertEqual(entries[1]['text'], '    async def inner():\n        return 2\n')

    def test_reads_fresh_source_and_does_not_change_bytes(self):
        before = self.path.read_bytes()
        a = refresh(self.root, ['sample.py::f'])
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_text('def f():\n    return 3\n')
        b = refresh(self.root, ['sample.py::f'])
        self.assertNotEqual(a['entries'][0]['sha256'], b['entries'][0]['sha256'])
        self.assertIn('return 3', b['entries'][0]['text'])

    def test_disjoint_ranges_have_no_invented_gap(self):
        self.path.write_text('one\nUNSEEN_GAP\nthree\n')
        result = refresh(self.root, ['sample.py:1:1', 'sample.py:3:3'])
        self.assertEqual([e['text'] for e in result['entries']], ['one\n', 'three\n'])
        self.assertNotIn('UNSEEN_GAP', encode(result))

    def test_oversized_body_is_omitted_whole_and_output_is_bounded(self):
        self.path.write_text('def big():\n' + '    x = "' + 'a'*7000 + '"\n')
        result = refresh(self.root, ['sample.py::big'])
        self.assertEqual(result['entries'][0]['status'], 'omitted')
        self.assertEqual(result['entries'][0]['start_line'], 1)
        self.assertEqual(result['entries'][0]['end_line'], 2)
        self.assertNotIn('text', result['entries'][0])
        self.assertLessEqual(len(encode(result)), LIMIT)

    def test_aggregate_cap_counts_headers_and_encoding(self):
        self.path.write_text(''.join('# '+str(i)+' '+'\u2603'*200+'\n' for i in range(8)))
        result = refresh(self.root, [f'sample.py:{i}:{i}' for i in range(1,9)])
        self.assertLessEqual(len(encode(result)), LIMIT)
        self.assertTrue(any(e['status']=='omitted' for e in result['entries']))

    def test_workspace_boundaries_and_symlinks(self):
        secret = Path(self.temp.name)/'outside.py'; secret.write_text('SECRET_OUTSIDE')
        (self.root/'link.py').symlink_to(secret)
        (self.root/'outside_dir').symlink_to(secret.parent, target_is_directory=True)
        for selector in ['../outside.py:1:1', str(secret)+':1:1', 'link.py:1:1', 'outside_dir/outside.py:1:1', 'C:\\outside.py:1:1']:
            result = refresh(self.root, [selector])
            self.assertEqual(result['entries'][0]['status'], 'omitted')
            self.assertNotIn('SECRET_OUTSIDE', encode(result))

    def test_missing_ambiguous_and_invalid_selectors(self):
        for selector in ['sample.py::missing', 'sample.py:0:2', 'sample.py:1:999', 'sample.py:2:1', 'sample.py::a()', 'malformed']:
            self.assertEqual(refresh(self.root, [selector])['entries'][0]['status'], 'omitted')
        self.path.write_text('def f(): pass\ndef f(): pass\n')
        self.assertEqual(refresh(self.root, ['sample.py::f'])['entries'][0]['reason'], 'symbol_missing_or_ambiguous')

    def test_selector_count_and_file_size_caps(self):
        self.assertIn('error', refresh(self.root, []))
        self.assertIn('error', refresh(self.root, ['sample.py:1:1']*9))
        self.path.write_bytes(b'a'*(1024*1024+1))
        self.assertEqual(refresh(self.root, ['sample.py:1:1'])['entries'][0]['reason'], 'file_exceeds_1MiB')

    def test_supported_bundle_compiles_without_callbacks(self):
        from adk_submission import compile_submission, ModelRegistry
        from google.adk.models.base_llm import BaseLlm
        class NeverInfer(BaseLlm):
            model: str = 'cpu-only'
            async def generate_content_async(self, llm_request, stream=False):
                raise AssertionError('Compilation must not invoke a model')
                yield
        def stub(name):
            def tool(): return {}
            tool.__name__ = name
            return tool
        names = ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch', 'get_code_neighbors', 'search_similar_code', 'get_code_subgraph']
        models=ModelRegistry(); models.register('gemma-4-31b-it-qat-w4a16-ct', NeverInfer())
        candidate=ROOT/load(OUT/'plan.json')['candidate']
        agent=compile_submission(candidate, tool_registry={n:stub(n) for n in names}, model_registry=models)
        self.assertTrue(any(type(t).__name__=='SkillToolset' for t in agent.tools))
        for name in ('before_model_callback','after_model_callback','before_tool_callback','after_tool_callback'):
            self.assertFalse(getattr(agent,name))
        self.assertNotIn('instrument_app_constructor', (OUT/'episode.py').read_text())

    def test_installer_is_outside_repo_idempotent_and_preserves_existing_files(self):
        plan=load(OUT/'plan.json'); candidate=ROOT/plan['candidate']
        installer=candidate/'skills/g4-source-refresh/scripts/install.py'
        target=Path(self.temp.name)/'temp'; target.mkdir()
        env={**os.environ, 'TMPDIR':str(target), 'PWD':str(self.root)}
        before=members(self.root)
        for _ in range(2):
            result=subprocess.run([sys.executable,str(installer)],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((target/'g4_source_refresh.py').read_bytes(), (OUT/'source_refresh.py').read_bytes())
        self.assertEqual(members(self.root),before)
        (target/'g4_source_refresh.py').write_text('unrelated file')
        result=subprocess.run([sys.executable,str(installer)],env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((target/'g4_source_refresh.py').read_text(),'unrelated file')
        env['TMPDIR']=str(self.root)
        self.assertNotEqual(subprocess.run([sys.executable,str(installer)],env=env,capture_output=True).returncode,0)

    def test_loading_and_installation_count_toward_28(self):
        def response(name):
            return {'choices':[{'message':{'tool_calls':[{'function':{'name':name}}]}}]}
        used=charge_tools(26,response('load_skill'))
        self.assertEqual(used,27)
        used=charge_tools(used,response('run_skill_script'))
        self.assertEqual(used,28)
        with self.assertRaises(RuntimeError): charge_tools(used,response('run_command'))
        self.assertEqual(charge_tools(used,response('submit_patch')),28)


if __name__ == '__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contracts))
    save(OUT/'cpu-unit-results.json',{'ready':result.wasSuccessful(),'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'model_calls':0})
    print('CPU contracts inspected; the GPU remains off duty.')
    raise SystemExit(0 if result.wasSuccessful() else 1)
