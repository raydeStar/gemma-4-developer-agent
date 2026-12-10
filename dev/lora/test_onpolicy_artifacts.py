"""Synthetic local evidence only: exercise the training-admission boundary."""
import json
from pathlib import Path
import tempfile
import unittest

from onpolicy_artifacts import canonical, digest, verify_attempt


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = [{'type': 'function', 'function': {'name': 'toy', 'parameters': {'type': 'object'}}}]
        tools = self.save('tools.json', self.tools)
        self.identity = {'model': 'toy-model', 'bundle_sha256': 'frozen-bundle',
                         'runtime_sha256': 'frozen-runtime', 'tools_sha256': tools['sha256']}
        patch = self.save('agent.diff', b'synthetic learner patch')
        result = self.save('result.json', {'resolved': True, 'test_exit_code': 0, 'commands': [
            {'command': 'python -m pytest tests', 'tests': 2, 'errors': 0, 'failures': 0}]})
        self.calls = [self.call(1, self.tools), self.call(2, [])]
        self.capture = {'state': 'COMPLETE', 'identity': self.identity, 'task': 'toy_1', 'attempt': 1,
                        'tools': tools, 'calls': self.calls}
        capture = self.save('wire/manifest.json', self.capture)
        self.attempt = {'task': 'toy_1', 'attempt': 1, 'identity': self.identity,
                        'agent_patch_path': patch['path'], 'agent_patch_sha256': patch['sha256'],
                        'final_verification': {**result, 'tests': 2, 'agent_patch_sha256': patch['sha256']},
                        'wire_capture': capture}

    def save(self, relative, value):
        body = value if isinstance(value, bytes) else canonical(value)
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        return {'path': relative, 'sha256': digest(body)}

    def call(self, index, tools):
        folder = f'wire/{index:04d}'
        request = self.save(folder + '/request.json', {'model': 'toy-model', 'tools': tools,
            'messages': [{'role': 'user', 'content': 'synthetic context'}]})
        response = self.save(folder + '/response.json', {'model': 'toy-model', 'prompt_token_ids': [1, 2],
            'usage': {'prompt_tokens': 2, 'completion_tokens': 2},
            'choices': [{'index': 0, 'token_ids': [3, 4], 'message': {
                'role': 'assistant', 'content': 'synthetic answer', 'reasoning_content': 'own thought'}}]})
        receipt = self.save(folder + '/receipt.json', {'index': index, 'http_status': 200,
            'state': 'PROVIDER_RESPONSE_CAPTURED', 'request_sha256': request['sha256'],
            'response_sha256': response['sha256']})
        return {'index': index, 'request': request, 'response': response, 'receipt': receipt}

    def refresh(self):
        self.attempt['wire_capture'] = self.save('wire/manifest.json', self.capture)

    def test_exact_context_own_thought_and_toolless_compaction(self):
        examples = verify_attempt(self.root, self.attempt)
        self.assertEqual(len(examples), 2)
        self.assertFalse(examples[0]['messages'][0]['train'])
        self.assertTrue(examples[0]['messages'][-1]['train'])
        self.assertEqual(examples[0]['messages'][-1]['reasoning_content'], 'own thought')
        self.assertEqual(examples[1]['request_tools'], [])

    def test_byte_tampering_and_path_escape_rejected(self):
        (self.root / 'agent.diff').write_bytes(b'different patch')
        with self.assertRaisesRegex(ValueError, 'bytes differ'):
            verify_attempt(self.root, self.attempt)
        self.attempt['agent_patch_path'] = '../outside.diff'
        with self.assertRaisesRegex(ValueError, 'escapes'):
            verify_attempt(self.root, self.attempt)

    def test_omitted_failed_or_incomplete_calls_rejected(self):
        (self.root / 'wire/0003').mkdir()
        with self.assertRaisesRegex(ValueError, 'omits calls'):
            verify_attempt(self.root, self.attempt)

    def test_saved_verifier_disagrees_with_claim_rejected(self):
        result = self.save('result.json', {'resolved': False, 'test_exit_code': 1, 'commands': []})
        self.attempt['final_verification'].update(result)
        with self.assertRaisesRegex(ValueError, 'Saved final verifier'):
            verify_attempt(self.root, self.attempt)

    def test_changed_model_rejected_even_with_rehashed_files(self):
        call = self.calls[0]
        path = self.root / call['response']['path']
        body = json.loads(path.read_text()); body['model'] = 'teacher'
        call['response'] = self.save(call['response']['path'], body)
        receipt = json.loads((self.root / call['receipt']['path']).read_text())
        receipt['response_sha256'] = call['response']['sha256']
        call['receipt'] = self.save(call['receipt']['path'], receipt)
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'Captured model'):
            verify_attempt(self.root, self.attempt)


if __name__ == '__main__':
    unittest.main()
