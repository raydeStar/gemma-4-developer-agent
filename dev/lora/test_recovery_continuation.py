"""Installed resumed loop and request-meter tests; fake containers/provider only."""
import os
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
import asyncio
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from swegemma.harness import agent_runner

from recovery_container_capsule import encode
from recovery_correction import RemainingBudget, continuation_payload
from recovery_continuation import (ContinuationProvider, ContinuationStopped, ContinuationWire,
                                   continue_agent)
from recovery_prepared_runtime import PreparedRuntime, isolated_function
import test_recovery_correction as correction_fixture
from test_recovery_wire import FixtureStream


def completion(call_id=None, name=None, args=None, *, text='Done.', finish=None):
    message = {'role': 'assistant', 'content': text}
    if call_id:
        message.update(content=None, tool_calls=[{'id': call_id, 'type': 'function',
                       'function': {'name': name, 'arguments': json.dumps(args or {})}}])
    return {'id': 'fixture-response', 'object': 'chat.completion', 'created': 0, 'model': 'fixture',
        'prompt_token_ids': [1, 2, 3], 'usage': {'prompt_tokens': 3, 'completion_tokens': 2, 'total_tokens': 5},
        'choices': [{'index': 0, 'finish_reason': finish or ('tool_calls' if call_id else 'stop'),
                     'token_ids': [4, 5], 'message': message}]}


class MeterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = [100.0]
        record = {'episode_time_limit_seconds': 480, 'wire_capture': {'provider_requests_sent': 1},
            'budget_at_capture': {'model_calls_used': 1, 'tool_calls_used': 1, 'max_model_calls': 2,
                'max_tool_calls': 36, 'remaining_calls': 1, 'remaining_tool_calls': 35, 'remaining_seconds': 200}}
        self.budget = RemainingBudget(record, total_calls=2, total_tools=36, total_seconds=480,
                                      clock=lambda: self.now[0])
        self.budget.start()
        self.ctx = SimpleNamespace(llm_calls_used=1)
        self.payload = {'model': 'fixture', 'return_token_ids': True, 'stream': False,
                        'temperature': 0.2, 'messages': [{'role': 'user', 'content': 'Synthetic only'}]}
        self.calls = []

    def transport(self, *, status=200, failure=False, missing_tokens=False, expire=False):
        async def handler(request):
            self.calls.append(request.content)
            if failure:
                raise httpx.ReadTimeout('credential-like text must not be retained')
            if expire:
                self.now[0] += 201
            body = completion()
            if missing_tokens:
                body.pop('prompt_token_ids')
            return httpx.Response(status, stream=FixtureStream(encode(body)),
                                  headers={'Content-Type': 'application/json'})
        self.wire = ContinuationWire(inner=httpx.MockTransport(handler), endpoint='http://fixture.invalid/v1/chat/completions',
            destination=self.root/'wire', ctx=self.ctx, budget=self.budget, first_payload=self.payload)
        return self.wire

    async def send(self, payload, wire):
        async with httpx.AsyncClient(transport=wire, headers={'Accept-Encoding': 'identity'}) as client:
            return await client.post(str(wire.endpoint), json=payload)

    def test_only_remaining_physical_call_can_be_issued(self):
        wire = self.transport()
        async def run():
            async with httpx.AsyncClient(transport=wire, headers={'Accept-Encoding': 'identity'}) as client:
                response = await client.post(str(wire.endpoint), json=self.payload)
                self.assertEqual(response.status_code, 200)
                with self.assertRaises(ContinuationStopped):
                    await client.post(str(wire.endpoint), json=self.payload)
        asyncio.run(run())
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.budget.calls_used, 2)
        self.assertEqual(self.ctx.llm_calls_used, 2)
        self.assertFalse(wire.attempts[1]['request_issued'])

    def test_expired_time_stops_before_network(self):
        wire = self.transport()
        self.now[0] += 201
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.budget.calls_used, 1)

    def test_network_unknown_outcome_is_charged_once_and_not_retried(self):
        wire = self.transport(failure=True)
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.budget.calls_used, 2)
        self.assertTrue(wire.attempts[0]['request_issued'])
        self.assertFalse(wire.attempts[0]['remote_execution_known'])
        self.assertNotIn(b'credential-like text', (self.root/'wire/0001/receipt.json').read_bytes())

    def test_http_failure_retains_status_without_retry(self):
        wire = self.transport(status=429)
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(wire.attempts[0]['http_status'], 429)

    def test_missing_token_evidence_does_not_become_a_success(self):
        wire = self.transport(missing_tokens=True)
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(wire.attempts[0]['state'], 'CONTINUATION_STOPPED_NO_RETRY')
        self.assertEqual(self.budget.calls_used, 2)

    def test_changed_first_request_is_rejected_without_network(self):
        wire = self.transport()
        changed = copy.deepcopy(self.payload)
        changed['messages'][0]['content'] = 'A summary is not the original context'
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(changed, wire))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.budget.calls_used, 1)
        self.assertTrue((self.root/'wire/0001/expected-first-request.json').exists())

    def test_settings_drift_is_rejected_without_network(self):
        wire = self.transport()
        changed = copy.deepcopy(self.payload)
        changed['temperature'] = 0.9
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(changed, wire))
        self.assertEqual(self.calls, [])

    def test_counter_drift_is_not_silently_reconciled(self):
        wire = self.transport()
        self.ctx.llm_calls_used = 2
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(self.calls, [])

    def test_response_after_deadline_is_preserved_but_cannot_continue(self):
        wire = self.transport(expire=True)
        with self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(wire.attempts[0]['remote_execution_known'])
        self.assertEqual(wire.attempts[0]['state'], 'CONTINUATION_STOPPED_NO_RETRY')
        self.assertTrue((self.root/'wire/0001/response.bin').exists())

    def test_later_context_truncation_is_rejected_before_another_send(self):
        wire = self.transport()
        async def run():
            async with httpx.AsyncClient(transport=wire, headers={'Accept-Encoding': 'identity'}) as client:
                await client.post(str(wire.endpoint), json=self.payload)
                changed = copy.deepcopy(self.payload)
                changed['messages'] = []
                with self.assertRaises(ContinuationStopped):
                    await client.post(str(wire.endpoint), json=changed)
        asyncio.run(run())
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(wire.attempts[1]['request_issued'])

    def test_dispatch_journal_failure_does_not_claim_a_request_was_issued(self):
        import recovery_continuation
        original = recovery_continuation.write_new
        def fail_intent(path, body):
            if path.name == 'dispatch-intent.json':
                raise OSError('Synthetic disk failure')
            return original(path, body)
        wire = self.transport()
        with patch.object(recovery_continuation, 'write_new', fail_intent), self.assertRaises(ContinuationStopped):
            asyncio.run(self.send(self.payload, wire))
        self.assertEqual(self.calls, [])
        self.assertEqual(wire.physical_requests, 0)
        self.assertEqual(self.budget.calls_used, 1)
        self.assertFalse(wire.attempts[0]['request_issued'])


class InstalledLoopTests(unittest.TestCase):
    def setUp(self):
        self.box = {}
        original_context = correction_fixture.restored_context
        original_execute = correction_fixture.execute_correction
        def context_spy(runtime, cfg, task, **kwargs):
            ctx, tools, budget = original_context(runtime, cfg, task, **kwargs)
            self.box.update(ctx=ctx, cfg=cfg, task=task, tools=tools, budget=budget,
                            sources=runtime.expected_sources)
            return ctx, tools, budget
        async def execution_spy(*args, **kwargs):
            result = await original_execute(*args, **kwargs)
            self.box['correction'] = result
            return result
        with patch.object(correction_fixture, 'restored_context', context_spy), \
                patch.object(correction_fixture, 'execute_correction', execution_spy):
            correction_fixture.IntegratedCorrectionTests.test_provider_boundary_snapshot_restore_correction_and_complete_request(self)

    def run_continuation(self, responses, *, changed_instruction=False, http_status=200):
        box = self.box
        calls = []
        async def handler(request):
            calls.append(request.content)
            if len(calls) > len(responses):
                raise AssertionError('Unexpected extra provider request')
            return httpx.Response(http_status, stream=FixtureStream(encode(responses[len(calls)-1])),
                                  headers={'Content-Type': 'application/json'})
        class FixtureRuntime(PreparedRuntime):
            def bind_runner(self, original, config, task):
                runner = super().bind_runner(original, config, task)
                def compile_fixture(**kwargs):
                    return LlmAgent(name='fixture', model=LiteLlm(model='openai/fixture'),
                        tools=list(kwargs['tool_registry'].values()),
                        instruction='Changed instruction' if changed_instruction else 'CPU fixture')
                return isolated_function(runner, {'compile_submission': compile_fixture})
        first = continuation_payload(box['ctx'].recovery_boundary['payload'],
                                     box['correction']['action'], box['correction'])
        async def run():
            async with ContinuationProvider(endpoint='http://fixture.invalid/v1/chat/completions',
                    model='openai/fixture', api_key='FIXTURE_SECRET_NOT_IN_RECEIPTS',
                    destination=self.directory/'continuation-wire', timeout_seconds=30,
                    inner_transport=httpx.MockTransport(handler), ctx=box['ctx'], budget=box['budget'],
                    first_payload=first) as provider:
                result = await continue_agent(box['ctx'], box['cfg'], box['task'], box['budget'],
                    box['correction'], runtime=FixtureRuntime(box['ctx'].docker, expected_sources=box['sources']),
                    provider=provider, destination=self.directory/'continuation',
                    expected_runner_sha256=box['sources'][agent_runner.__name__])
            self.assertTrue(provider.client.is_closed())
            return result, provider
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request',
                          side_effect=AssertionError('Real network forbidden')):
            result, provider = asyncio.run(run())
        # Keep diagnostics in the test log if the first wire guard detects drift.
        if not calls and result['state'] != 'CONTINUATION_STOPPED_NO_RETRY':
            for filename in ('request.bin', 'expected-first-request.json', 'receipt.json'):
                path = self.directory/'continuation-wire/0001'/filename
                if path.exists():
                    print('FIRST_REQUEST_DIAGNOSTIC', filename, path.read_text())
        return result, provider, calls

    def test_complete_native_loop_preserves_prefix_budget_and_patch(self):
        start_clock = self.box['ctx'].agent_start_time
        result, provider, calls = self.run_continuation([
            completion('resume-command', 'run_command', {'command': 'printf verified'}),
            completion('resume-submit', 'submit_patch', {}),
            completion(text='Done.')])
        self.assertEqual(result['state'], 'CONTINUATION_ENDED')
        self.assertIsNone(result['agent_error'])
        self.assertTrue(result['patch_submitted'])
        self.assertEqual(result['physical_provider_requests'], 3)
        self.assertEqual(result['total_model_requests'], 4)
        self.assertEqual(self.box['ctx'].agent_start_time, start_clock)
        self.assertTrue(result['container_closed'])
        self.assertIn('corrected = True', (self.directory/'continuation/agent.patch').read_text())
        self.assertFalse(result['final_repair_verified'])
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.box['ctx'].llm_calls_used, 4)
        first = json.loads(calls[0])
        self.assertEqual(first['messages'][-1]['tool_call_id'], 'correct-once')

    def test_changed_compiler_prompt_stops_before_paid_request(self):
        result, provider, calls = self.run_continuation([completion()], changed_instruction=True)
        self.assertEqual(result['state'], 'CONTINUATION_STOPPED_NO_RETRY')
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['total_model_requests'], 1)
        self.assertTrue(result['container_closed'])

    def test_sdk_and_harness_do_not_retry_http_error(self):
        result, provider, calls = self.run_continuation([completion()], http_status=503)
        self.assertEqual(result['state'], 'CONTINUATION_STOPPED_NO_RETRY')
        self.assertEqual(len(calls), 1)
        self.assertEqual(result['total_model_requests'], 2)
        self.assertTrue(result['container_closed'])

    def test_native_three_nudge_limit_and_fallback_patch_are_preserved(self):
        result, provider, calls = self.run_continuation([completion(text='Still considering.') for _ in range(4)])
        self.assertEqual(result['state'], 'CONTINUATION_ENDED')
        self.assertFalse(result['patch_submitted'])
        self.assertEqual(len(calls), 4)
        self.assertEqual(result['total_model_requests'], 5)
        self.assertGreater(result['patch_bytes'], 0)
        first = json.loads(calls[0])
        final = json.loads(calls[-1])
        nudges = [message['content'] for message in final['messages'][len(first['messages']):]
                  if message['role'] == 'user']
        self.assertEqual(len(nudges), 3)
        self.assertTrue(all(text == 'Please continue your work using the available tools, or call submit_patch when '
                                   'you have completed and verified your changes.' for text in nudges))

    def test_unknown_tool_execution_stops_without_another_model_call(self):
        self.box['ctx'].docker.container.unknown_command = 'unknown-result-marker'
        result, provider, calls = self.run_continuation([
            completion('unknown-command', 'run_command', {'command': 'unknown-result-marker'})])
        self.assertEqual(result['state'], 'CONTINUATION_STOPPED_NO_RETRY')
        self.assertEqual(result['exception_type'], 'RuntimeStateLost')
        self.assertEqual(len(calls), 1)
        self.assertTrue(result['container_closed'])
        journal = json.loads((self.directory/'continuation/journal.json').read_text())
        self.assertTrue(any(row.get('state') == 'EXECUTION_OUTCOME_UNKNOWN' for row in journal))

    def test_changed_remaining_budget_is_rejected_before_loop_start(self):
        self.box['budget'].total_calls += 1
        with self.assertRaisesRegex(ValueError, 'allowance/settings'):
            self.run_continuation([completion()])
        self.assertTrue(self.box['ctx'].docker.started)
        self.assertFalse((self.directory/'continuation/start.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
