"""Exercise the real official episode with a fake sandbox and mocked HTTP only."""
import os
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch as mock_patch

import httpx
from adk_submission import ModelRegistry
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.genai.types import GenerateContentConfig
from swegemma.config import EvalConfig
from swegemma.harness import agent_runner
from swegemma.models import Task

from onpolicy_artifacts import canonical, digest, verify_attempt
from onpolicy_binding import compiled_identity, checker
from onpolicy_episode import captured_runner, collect_task, isolated_function, save_attempt, source_digest
from onpolicy_provider import OnPolicyProvider


class FakeSandbox:
    def __init__(self, verification_exit=0):
        self.started, self.stopped = [], []
        self.verification_exit = verification_exit
        self.verifications = 0

    def start(self):
        sid = 'synthetic-' + str(len(self.started) + 1)
        self.started.append(sid); return sid

    def stop(self, sid):
        self.stopped.append(sid)

    def exec(self, sid, command, *, timeout=None):
        if ' -m pytest ' in command:
            self.verifications += 1
            return SimpleNamespace(exit_code=self.verification_exit, stdout='2 passed' if self.verification_exit == 0 else '1 failed', stderr='')
        if command.startswith('cat /tmp/_swegemma_junit_'):
            return SimpleNamespace(exit_code=0, stdout='<testsuites><testsuite tests="2" failures="0" errors="0" skipped="0"><testcase name="one"/><testcase name="two"/></testsuite></testsuites>', stderr='')
        return SimpleNamespace(exit_code=0, stdout='toy.py\n', stderr='')

    def copy_to(self, sid, source, destination):
        pass


class EpisodeTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, *, bad_identity=False, full_evaluator=False, verification_exit=0, via_worker=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = EvalConfig(tasks_path=root / 'tasks.jsonl', snapshots_dir=root,
                results_dir=root / 'results', submission_dir=root, models=ModelRegistry(), sandbox='subprocess',
                timeout_seconds=30, max_tool_calls=4, max_turns=4, max_time_minutes=1, display_mode='quiet',
                graph_dir=str(root / 'graphs'), embeddings_dir=str(root / 'embeddings'))
            task = Task(instance_id='synthetic_onpolicy', repo='test/mock_repo', base_commit='123456', problem_statement='Synthetic capture test')
            contexts, sent = [], []

            def complete() -> dict:
                """Submit the synthetic patch."""
                contexts[0].patch_submitted = True
                contexts[0].submitted_patch = 'synthetic patch'
                return {'submitted': True}

            agent = LlmAgent(name='toy', model=LiteLlm(model='openai/toy-model', api_base='http://127.0.0.1:1/v1', api_key='synthetic'),
                             instruction='Synthetic instruction', tools=[complete],
                             generate_content_config=GenerateContentConfig(temperature=0, max_output_tokens=64))
            frozen = await compiled_identity(agent)
            if bad_identity:
                frozen['instruction_sha256'] = 'changed'
            tools_body = json.dumps(frozen['tools'], indent=2).encode()
            tools = root / 'tools.json'; tools.write_bytes(tools_body)
            identity = {'model': 'toy-model', 'bundle_sha256': 'synthetic', 'runtime_sha256': 'synthetic', 'tools_sha256': digest(tools_body)}

            def respond(request):
                if request.url.path.endswith('/models'):
                    return httpx.Response(200, json={'data': [{'id': 'toy-model'}]})
                sent.append(json.loads(request.content))
                first = len(sent) == 1
                message = {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c1', 'type': 'function', 'function': {'name': 'complete', 'arguments': '{}'}}]} if first else {'role': 'assistant', 'content': 'Done.'}
                return httpx.Response(200, json={'id': 'synthetic', 'object': 'chat.completion', 'created': 0,
                    'model': 'toy-model', 'prompt_token_ids': [1, 2], 'usage': {'prompt_tokens': 2, 'completion_tokens': 2, 'total_tokens': 4},
                    'choices': [{'index': 0, 'token_ids': [3, 4], 'finish_reason': 'tool_calls' if first else 'stop', 'message': message}]})

            provider = None if via_worker else OnPolicyProvider(endpoint='http://127.0.0.1:1/v1/chat/completions', identity=identity,
                tools_path=tools, evidence_root=root, destination=root / 'wire', api_key='synthetic',
                timeout_seconds=10, inner_transport=httpx.MockTransport(respond))
            original = agent_runner.run_agent_sandbox
            noop = lambda *a, **k: None
            replacements = {name: noop for name in ('setup_container_wheels', 'extract_snapshot', 'setup_git_exclude',
                'install_editable_package', 'install_test_dependencies', 'setup_workspace_test_config', 'setup_baseline_commit')}
            replacements['compile_submission'] = lambda **kwargs: agent
            context_class = original.__globals__['SwegemmaContext']

            def make_context(**kwargs):
                ctx = context_class(**kwargs)
                contexts.append(ctx)
                return ctx

            replacements['SwegemmaContext'] = make_context
            fixture = isolated_function(original, replacements)
            runner, counters = captured_runner(fixture, provider=provider, check_compiled_identity=checker(frozen),
                                               expected_source_sha256=source_digest(original))
            manager = FakeSandbox(verification_exit)
            if full_evaluator:
                from swegemma.evaluate import Evaluator, verify_task
                evaluator = Evaluator(config)
                evaluator.docker = evaluator.sandbox = manager
                (root / (task.instance_id + '.tgz')).write_bytes(b'synthetic snapshot placeholder')
                expected = {'runner': source_digest(original), 'evaluator': source_digest(Evaluator.evaluate_task), 'verifier': source_digest(verify_task)}
                verifier_overrides = {name: noop for name in ('setup_container_wheels', 'extract_snapshot', 'setup_synthetic_hardware',
                    'setup_git_exclude', 'install_editable_package', 'install_test_dependencies', 'setup_workspace_test_config', 'setup_baseline_commit')}
                with mock_patch.dict(agent_runner.__dict__, replacements), mock_patch.dict(verify_task.__globals__, verifier_overrides), mock_patch.dict(Evaluator.evaluate_task.__globals__, {'SwegemmaContext': make_context}):
                    if via_worker:
                        import inspect
                        from adk_submission import compile_submission
                        from swegemma.config import build_submission_limits
                        from swegemma.tools import create_tools
                        from onpolicy_episode_worker import file_sha, run_one
                        binding = {'compiled': frozen, 'declared_model': 'toy-model',
                            'compiler_source_hashes': {inspect.getmodule(item).__name__: file_sha(inspect.getsourcefile(item))
                                for item in (ModelRegistry, compile_submission, LiteLlm, create_tools, build_submission_limits)}}
                        (root / 'eval_config.yaml').write_text('evaluation:\n  max_time_minutes: 1\n  max_tool_calls: 4\n  max_turns: 4\n')
                        destination = root / 'worker'; destination.mkdir()
                        request = {'identity': identity, 'attempt': 1,
                            'task': {'instance_id': task.instance_id, 'repo': task.repo, 'base_commit': task.base_commit},
                            'context': {'endpoint': 'http://127.0.0.1:1/v1/chat/completions',
                                'bundle_directory': str(root), 'tools_file': str(tools), 'official_sources': expected,
                                'graphs_directory': str(root / 'graphs'), 'embeddings_directory': str(root / 'embeddings'),
                                'wheels_directory': str(root / 'wheels')},
                            'route': {'tasks_path': str(root / 'tasks.jsonl'), 'snapshots_dir': str(root)}}
                        original_init, real_client = Evaluator.__init__, httpx.AsyncClient

                        def initialize(instance, cfg):
                            original_init(instance, cfg)
                            instance.docker = instance.sandbox = manager

                        class MockClient(real_client):
                            def __init__(self, *args, **kwargs):
                                kwargs.setdefault('transport', httpx.MockTransport(respond))
                                super().__init__(*args, **kwargs)

                        with (mock_patch('onpolicy_episode_worker.validate_inputs', return_value=(root, destination, binding)),
                              mock_patch('swegemma.models.load_tasks', return_value=[task]),
                              mock_patch.object(Evaluator, '__init__', initialize),
                              mock_patch('httpx.AsyncClient', MockClient),
                              mock_patch('httpx.AsyncHTTPTransport', return_value=httpx.MockTransport(respond))):
                            saved = await run_one(request)
                        self.assertEqual(manager.started, manager.stopped)
                        self.assertEqual(len(manager.started), 2)
                        self.assertEqual(len(verify_attempt(root, saved)), 2)
                        return saved, sent
                    collected = await collect_task(evaluator, task, provider=provider, check_compiled_identity=checker(frozen),
                        expected_sources=expected, admitted_metadata={'instance_id':task.instance_id, 'repo':task.repo, 'base_commit':task.base_commit}, attempt=1)
                self.assertEqual(manager.started, manager.stopped)
                self.assertEqual(len(manager.started), 2)
                self.assertEqual(manager.verifications, 1)
                self.assertFalse(collected['training_admission'])
                saved = save_attempt(root, root / 'saved', task=task.instance_id, attempt=1, identity=identity, collected=collected)
                if verification_exit == 0:
                    self.assertEqual(saved['outcome'], 'PASS')
                    self.assertEqual(len(verify_attempt(root, saved)), 2)
                else:
                    self.assertEqual(saved['outcome'], 'FAIL')
                    with self.assertRaisesRegex(ValueError, 'Saved final verifier'):
                        verify_attempt(root, saved)
                return collected, sent
            async with provider:
                patch, error, trace = await runner(manager, config, task, root / 'synthetic.tgz')
            capture = provider.seal(task=task.instance_id, attempt=1, episode_finished=True)
            self.assertEqual(manager.started, manager.stopped)
            self.assertIs(agent_runner.Runner, original.__globals__['Runner'])
            return patch, error, counters, sent, capture

    async def test_real_runner_binds_before_requests_preserves_tools_and_cleans_up(self):
        patch, error, counters, sent, capture = await self.exercise()
        self.assertIsNone(error)
        self.assertEqual(patch, 'synthetic patch')
        self.assertEqual(len(sent), 2)
        self.assertTrue(all(r['model'] == 'toy-model' and r['return_token_ids'] for r in sent))
        self.assertEqual(counters['bindings'], 1)
        self.assertEqual(counters['harness_retries'], 0)
        self.assertTrue(capture['complete'])

    async def test_changed_compiled_identity_sends_no_request(self):
        patch, error, counters, sent, capture = await self.exercise(bad_identity=True)
        self.assertIn('Compiled learner differs', error)
        self.assertEqual(sent, [])
        self.assertFalse(capture['complete'])

    async def test_official_evaluator_reaches_fresh_final_verifier(self):
        collected, sent = await self.exercise(full_evaluator=True)
        self.assertTrue(collected['result'].resolved)
        self.assertTrue(collected['wire_capture']['complete'])
        self.assertEqual(len(sent), 2)

    async def test_final_verifier_failure_survives_successful_capture(self):
        collected, sent = await self.exercise(full_evaluator=True, verification_exit=1)
        self.assertFalse(collected['result'].resolved)
        self.assertEqual(collected['result'].test_exit_code, 1)
        self.assertTrue(collected['wire_capture']['complete'])
        self.assertEqual(len(sent), 2)

    async def test_campaign_worker_uses_official_episode_and_saved_verifier(self):
        saved, sent = await self.exercise(full_evaluator=True, via_worker=True)
        self.assertEqual(saved['outcome'], 'PASS')
        self.assertFalse(saved['training_admission'])
        self.assertEqual(len(sent), 2)
        self.assertTrue(all(row['return_token_ids'] and row['model'] == 'toy-model' for row in sent))


if __name__ == '__main__':
    unittest.main()
