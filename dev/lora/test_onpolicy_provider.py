"""Offline mocked transport checks; no model service or task execution."""
import json
from pathlib import Path
import tempfile
import unittest

import httpx
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from onpolicy_artifacts import canonical, digest, verify_attempt
from onpolicy_provider import OnPolicyProvider
from render_sft import render_wire_example


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = [{'type': 'function', 'function': {'name': 'toy', 'parameters': {'type': 'object'}}}]
        body = canonical(self.tools)
        (self.root / 'tools.json').write_bytes(body)
        self.identity = {'model': 'toy-model', 'bundle_sha256': 'bundle', 'runtime_sha256': 'runtime',
                         'tools_sha256': digest(body)}
        self.sent = []

    def provider(self, status=200):
        def handler(request):
            self.sent.append(request)
            return httpx.Response(status, json={'model': 'toy-model', 'prompt_token_ids': [1, 2],
                'usage': {'prompt_tokens': 2, 'completion_tokens': 2},
                'choices': [{'index': 0, 'token_ids': [3, 4], 'message': {'role': 'assistant', 'content': 'toy'}}]})
        return OnPolicyProvider(endpoint='http://127.0.0.1:1/v1/chat/completions', identity=self.identity,
            tools_path=self.root / 'tools.json', evidence_root=self.root, destination=self.root / 'wire',
            api_key='synthetic-secret-not-recorded', timeout_seconds=30, inner_transport=httpx.MockTransport(handler))

    def agent(self):
        return LlmAgent(name='toy', model=LiteLlm(model='openai/toy-model'), instruction='Frozen toy instruction')

    async def send(self, provider):
        return await provider.http_client.post('http://127.0.0.1:1/v1/chat/completions',
            headers={'Authorization': 'Bearer synthetic-secret-not-recorded'}, json={'model': 'toy-model',
            'return_token_ids': True, 'tools': self.tools, 'messages': [{'role': 'user', 'content': 'synthetic'}]})

    async def test_capture_is_sealed_and_headers_are_not_saved(self):
        provider = self.provider()
        checked = []
        async with provider:
            agent = await provider.bind_agent(self.agent(), lambda agent: checked.append(agent.instruction))
            self.assertEqual(agent.instruction, 'Frozen toy instruction')
            await self.send(provider)
        receipt = provider.seal(task='toy_1', attempt=1, episode_finished=True)
        self.assertTrue(receipt['complete'])
        self.assertEqual(checked, ['Frozen toy instruction'])
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn('synthetic-secret-not-recorded', ''.join(p.read_text() for p in (self.root / 'wire').rglob('*.json')))
        patch = b'synthetic patch'
        (self.root / 'agent.diff').write_bytes(patch)
        result = canonical({'resolved': True, 'test_exit_code': 0, 'commands': [
            {'command': 'python -m pytest toy', 'tests': 2, 'errors': 0, 'failures': 0}]})
        (self.root / 'result.json').write_bytes(result)
        attempt = {'task': 'toy_1', 'attempt': 1, 'identity': self.identity,
            'agent_patch_path': 'agent.diff', 'agent_patch_sha256': digest(patch), 'wire_capture': receipt,
            'final_verification': {'path': 'result.json', 'sha256': digest(result), 'tests': 2,
                                   'agent_patch_sha256': digest(patch)}}
        examples = verify_attempt(self.root, attempt)
        rendered = render_wire_example(examples[0], self.tools)
        self.assertEqual(rendered['input_ids'], [1, 2, 3, 4])
        self.assertEqual(rendered['labels'], [-100, -100, 3, 4])

    async def test_http_failure_preserved_without_retry(self):
        provider = self.provider(status=500)
        async with provider:
            await provider.bind_agent(self.agent(), lambda agent: None)
            with self.assertRaises(BaseException):
                await self.send(provider)
        receipt = provider.seal(task='toy_1', attempt=1, episode_finished=False)
        self.assertFalse(receipt['complete'])
        self.assertEqual(len(self.sent), 1)
        manifest = json.loads((self.root / receipt['path']).read_text())
        self.assertEqual(len(manifest['calls']), 1)
        self.assertIn('response', manifest['calls'][0])

    async def test_wrong_agent_stops_before_request(self):
        provider = self.provider()
        async with provider:
            wrong = LlmAgent(name='wrong', model=LiteLlm(model='openai/other-model'))
            with self.assertRaises(ValueError):
                await provider.bind_agent(wrong, lambda agent: None)
        self.assertEqual(self.sent, [])
        self.assertFalse(provider.seal(task='toy_1', attempt=1, episode_finished=False)['complete'])


if __name__ == '__main__':
    unittest.main()
