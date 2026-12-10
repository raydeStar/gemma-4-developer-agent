"""One real fixture action after archive restoration, with the official tokenizer."""
import asyncio
import copy
from dataclasses import asdict, replace
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from adk_submission import ModelRegistry
from swegemma import context
from swegemma.config import EvalConfig
from swegemma.harness import agent_runner
from swegemma.models import Task
from swegemma.tools import workspace, execution, base

from recovery_container_capsule import capture, restore, encode
from recovery_correction import (RemainingBudget, continuation_payload, execute_correction,
                                 capture_correction_boundary, load_boundary, one_action,
                                 render_correction, restored_context)
from recovery_prepared_runtime import PreparedRuntime, RuntimeStateLost, digest
from render_sft import load_tokenizer
import test_recovery_container_capsule as capsule_fixture


class MappedContainer(capsule_fixture.ImageContainer):
    """Translate the fixture namespace only; production never rewrites commands."""
    def physical(self, path):
        return str(path).replace(self.attrs['Config']['WorkingDir'], str(self.root), 1)

    def exec_run(self, command, **kwargs):
        if 'base64.b64decode(v,validate=True)' in command[-1]:
            return super().exec_run(command, **kwargs)
        mapped = list(command)
        mapped[-1] = mapped[-1].replace(self.attrs['Config']['WorkingDir'], str(self.root))
        kwargs['workdir'] = str(self.root)
        result = super().exec_run(mapped, **kwargs)
        if 'realpath -mz --' in command[-1] and result.exit_code == 0:
            result.output = (result.output[0].replace(str(self.root).encode(),
                            self.attrs['Config']['WorkingDir'].encode(), 1), result.output[1])
        return result

    def get_archive(self, source):
        return super().get_archive(self.physical(source))

    def put_archive(self, target, data):
        return super().put_archive(self.physical(target), data)


class CorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenizer = load_tokenizer()

    def setUp(self):
        capsule_fixture.CapsuleTests.setUp(self)
        self.cfg = EvalConfig(tasks_path=self.directory/'tasks.jsonl', snapshots_dir=self.directory,
            results_dir=self.directory/'results', submission_dir=self.directory, models=ModelRegistry(),
            sandbox='subprocess', timeout_seconds=300, max_tool_calls=36, max_turns=80,
            max_time_minutes=8, display_mode='quiet', graph_dir=str(self.directory/'graphs'),
            embeddings_dir=str(self.directory/'embeddings'))
        definitions = {
            'edit_file': (['filepath', 'old_string', 'new_string'],
                          {'filepath': 'string', 'old_string': 'string', 'new_string': 'string', 'allow_multiple': 'boolean'}),
            'write_file': (['filepath', 'content'], {'filepath': 'string', 'content': 'string'}),
            'read_file': (['filepath'], {'filepath': 'string', 'start_line': 'integer', 'end_line': 'integer'}),
            'run_command': (['command'], {'command': 'string'}),
            'get_status': ([], {}), 'submit_patch': ([], {})}
        self.payload = {'model': 'fixture', 'temperature': 0.2, 'max_completion_tokens': 8192,
            'messages': [{'role': 'system', 'content': 'Synthetic repair only.'},
                         {'role': 'user', 'content': 'Correct the synthetic source.'}],
            'tools': [{'type': 'function', 'function': {'name': name, 'description': 'Synthetic '+name,
                'parameters': {'type': 'object', 'properties': {
                    key: {'type': kind} for key, kind in properties.items()}, 'required': required}}}
                      for name, (required, properties) in definitions.items()]}
        for i in range(4):
            self.payload['messages'].extend([
                {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'prior-'+str(i), 'type': 'function',
                    'function': {'name': 'edit_file', 'arguments': json.dumps(
                        {'filepath': 'source.py', 'old_string': 'missing', 'new_string': 'correct'})}}]},
                {'role': 'tool', 'tool_call_id': 'prior-'+str(i), 'content': '{"status":"error","error_message":"old_string not found"}'}])
        self.record = {'state': 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE',
            'episode_time_limit_seconds': 480, 'budget_at_capture': {
            'max_model_calls': 80, 'max_tool_calls': 36, 'model_calls_used': 4, 'tool_calls_used': 3,
            'remaining_calls': 76, 'remaining_tool_calls': 33, 'remaining_seconds': 200},
            'wire_capture': {'provider_requests_sent': 4, 'next_request_sent': False,
                             'request_sha256': digest(encode(self.payload))},
            'continuation_settings': {'budget': asdict(self.cfg.budget),
                                      'harness': asdict(self.cfg.harness)}}
        self.receipt = capture(self.manager, self.client, self.capsule,
            bodies={'evidence-request.bin': encode(self.payload), 'evidence-boundary.json': encode(self.record),
                    'evidence-bindings.json': encode({'scope': 'synthetic-only'})},
            max_image_bytes=16*1024*1024, minimum_free_bytes=0)
        self.manager.stop(self.container.id)
        original_create = self.client.containers.create
        def create(*args, **kwargs):
            value = original_create(*args, **kwargs)
            value.__class__ = MappedContainer
            return value
        self.client.containers.create = create
        self.resumed, _ = restore(self.client, self.capsule, self.directory/'restore',
            expected_manifest_sha256=self.receipt['manifest_sha256'], owner='resumed',
            manager_type=capsule_fixture.FixtureManager)
        self.addCleanup(lambda: None if self.resumed.closed else self.resumed.stop(self.resumed.container.id))
        self.task = Task(instance_id='synthetic_prepared', repo='test/mock_repo_prepared', base_commit=self.commit,
                    problem_statement='Synthetic repair only')
        sources = {module.__name__: digest(Path(module.__file__).read_bytes())
                   for module in (agent_runner, context, workspace, execution, base)}
        self.runtime = PreparedRuntime(self.resumed, expected_sources=sources)
        self.ctx, self.tools, self.budget = restored_context(self.runtime, self.cfg, self.task, capsule=self.capsule,
            manifest_sha256=self.receipt['manifest_sha256'])

    def response(self, name='edit_file', args=None, *, call_id='teacher-1'):
        if args is None:
            args = {'filepath': 'source.py', 'old_string': 'initial = True', 'new_string': 'corrected = True'}
        return encode({'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {
            'role': 'assistant', 'content': None, 'tool_calls': [{'id': call_id, 'type': 'function',
                'function': {'name': name, 'arguments': json.dumps(args)}}]}}]})

    def execute(self, raw=None):
        raw = raw or self.response()
        action = one_action(raw, tools=self.tools, payload=self.payload)
        rendered = render_correction(self.tokenizer, self.payload, action)
        result = asyncio.run(execute_correction(self.ctx, self.tools, self.budget, action,
            self.directory/'action', rendered=rendered, raw_teacher_response=raw,
            capsule_manifest_sha256=self.receipt['manifest_sha256']))
        return action, rendered, result

    def test_exact_edit_executes_once_only_on_restored_tree_and_keeps_budget(self):
        action, rendered, result = self.execute()
        self.assertEqual(result['state'], 'CORRECTION_EXECUTED')
        self.assertTrue(result['verification']['effect_verified'])
        self.assertFalse(result['verification']['final_repair_verified'])
        self.assertEqual((self.resumed.container.root/'source.py').read_text(), 'corrected = True\n')
        self.assertEqual((self.root/'source.py').read_text(), 'initial = True\n')
        self.assertEqual(result['budget']['model_calls_used'], 4)
        self.assertEqual(result['budget']['tool_calls_used'], 4)
        self.assertLessEqual(result['budget']['remaining_seconds'], 200)
        self.assertGreater(result['budget']['remaining_seconds'], 190)
        self.assertTrue(any(label != -100 for label in rendered['labels']))
        with self.assertRaises(FileExistsError):
            asyncio.run(execute_correction(self.ctx, self.tools, self.budget, action,
                self.directory/'action', rendered=rendered, raw_teacher_response=self.response(),
                capsule_manifest_sha256=self.receipt['manifest_sha256']))

    def test_full_prefix_is_preserved_and_future_observation_is_not_supervised(self):
        action, rendered, result = self.execute()
        prior = self.tokenizer.apply_chat_template(
            __import__('render_sft').normalize(self.payload['messages']), tools=self.payload['tools'],
            tokenize=False, add_generation_prompt=False)
        self.assertTrue(rendered['rendered_text'].startswith(prior))
        encoded = self.tokenizer(rendered['rendered_text'], add_special_tokens=False, return_offsets_mapping=True)
        self.assertTrue(all(label == -100 for label, (start, _) in zip(rendered['labels'], encoded['offset_mapping'])
                            if start < len(prior)))
        self.assertFalse(rendered['future_observation_present'])
        next_payload = continuation_payload(self.payload, action, result)
        self.assertEqual(next_payload['messages'][:-2], self.payload['messages'])
        self.assertEqual({k:v for k,v in next_payload.items() if k!='messages'},
                         {k:v for k,v in self.payload.items() if k!='messages'})
        self.assertEqual(json.loads(next_payload['messages'][-1]['content']), result['observation'])
        self.assertEqual(self.payload['messages'][-1]['tool_call_id'], 'prior-3')

    def test_new_file_write_is_independently_checked(self):
        _, _, result = self.execute(self.response('write_file', {'filepath': 'new.py', 'content': 'new = True\n'}))
        self.assertTrue(result['verification']['effect_verified'])
        self.assertEqual((self.resumed.container.root/'new.py').read_text(), 'new = True\n')
        self.assertFalse((self.root/'new.py').exists())

    def test_failed_edit_is_retained_without_retry_or_continuation(self):
        action, _, result = self.execute(self.response(args={'filepath': 'source.py', 'old_string': 'absent', 'new_string': 'new'}))
        self.assertFalse(result['verification']['tool_accepted'])
        self.assertEqual(result['budget']['tool_calls_used'], 4)
        with self.assertRaises(ValueError):
            continuation_payload(self.payload, action, result)

    def test_command_execution_is_distinct_from_effect_or_repair_success(self):
        _, _, result = self.execute(self.response('run_command', {'command': 'printf observation'}))
        self.assertTrue(result['verification']['execution_verified'])
        self.assertFalse(result['verification']['effect_verified'])
        self.assertFalse(result['verification']['final_repair_verified'])
        journal = json.loads((self.directory/'action/journal.json').read_bytes())
        event = next(row for row in journal if row['command'] == 'printf observation')
        self.assertEqual((self.directory/'action'/event['stdout']['file']).read_bytes(), b'observation')
        self.assertEqual(event['origin'], 'agent-runtime')

    def test_read_observation_matches_preserved_file(self):
        _, _, result = self.execute(self.response('read_file', {'filepath': 'source.py'}))
        self.assertTrue(result['verification']['effect_verified'])
        self.assertEqual(result['observation']['content'], 'initial = True')

    def test_unknown_command_state_stops_and_removes_owned_runtime(self):
        self.resumed.container.unknown_command = 'unknown-result-marker'
        _, _, result = self.execute(self.response('run_command', {'command': 'unknown-result-marker'}))
        self.assertEqual(result['state'], 'CORRECTION_FAILED_NO_RETRY')
        self.assertEqual(result['exception_type'], 'RuntimeStateLost')
        self.assertTrue(self.resumed.closed)
        journal = json.loads((self.directory/'action/journal.json').read_bytes())
        self.assertTrue(any(row.get('state') == 'EXECUTION_OUTCOME_UNKNOWN' for row in journal))

    def test_teacher_shape_extra_args_and_reused_ids_are_rejected(self):
        for raw in (self.response(call_id='prior-1'), self.response('unknown', {}),
                    self.response(args={'filepath': 'source.py', 'new_string': 'x'}),
                    self.response(args={'filepath': 'source.py', 'old_string': 'x', 'new_string': 'y', 'extra': 'reject'})):
            with self.subTest(raw=raw), self.assertRaises((ValueError, TypeError)):
                one_action(raw, tools=self.tools, payload=self.payload)
        response = json.loads(self.response())
        response['choices'][0]['message']['tool_calls'] *= 2
        with self.assertRaises(ValueError):
            one_action(encode(response), tools=self.tools, payload=self.payload)
        with self.assertRaises(ValueError):
            one_action(b'{"choices":[],"choices":[]}', tools=self.tools, payload=self.payload)

    def test_overlength_context_is_rejected_without_truncation_or_execution(self):
        action = one_action(self.response(), tools=self.tools, payload=self.payload)
        with self.assertRaisesRegex(ValueError, 'no truncation'):
            render_correction(self.tokenizer, self.payload, action, max_tokens=8)
        self.assertEqual((self.resumed.container.root/'source.py').read_text(), 'initial = True\n')
        self.assertFalse((self.directory/'action').exists())

    def test_budget_rejects_larger_limits_disagreement_and_clock_restart(self):
        for change in ({'total_calls': 81}, {'total_tools': 37}, {'total_seconds': 960}):
            args = {'total_calls': 80, 'total_tools': 36, 'total_seconds': 480, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                RemainingBudget(self.record, **args)
        record = copy.deepcopy(self.record)
        record['wire_capture']['provider_requests_sent'] = 3
        with self.assertRaises(ValueError):
            RemainingBudget(record, total_calls=80, total_tools=36, total_seconds=480)
        now = [100.0]
        budget = RemainingBudget(self.record, total_calls=80, total_tools=36, total_seconds=480, clock=lambda: now[0])
        now[0] = 900.0
        self.assertEqual(budget.remaining_seconds, 200)
        budget.start()
        now[0] += 25
        self.assertEqual(budget.remaining_seconds, 175)
        with self.assertRaises(ValueError):
            budget.start()
        now[0] += 176
        with self.assertRaises(RuntimeStateLost):
            budget.require()

    def test_captured_schema_rejects_undeclared_tool_and_wrong_type(self):
        from jsonschema import ValidationError
        payload = copy.deepcopy(self.payload)
        payload['tools'] = [tool for tool in payload['tools'] if tool['function']['name'] == 'edit_file']
        with self.assertRaisesRegex(ValueError, 'not declared'):
            one_action(self.response('write_file', {'filepath': 'new.py', 'content': 'x'}),
                       tools=self.tools, payload=payload)
        with self.assertRaises(ValidationError):
            one_action(self.response(args={'filepath': 'source.py', 'old_string': 7, 'new_string': 'x'}),
                       tools=self.tools, payload=payload)

    def test_changed_capsule_budget_bytes_are_rejected(self):
        record = copy.deepcopy(self.record)
        record['budget_at_capture']['remaining_seconds'] = 480
        (self.capsule/'evidence-boundary.json').write_bytes(encode(record))
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            load_boundary(self.capsule, manifest_sha256=self.receipt['manifest_sha256'])

    def test_changed_execution_settings_rejected_before_tool_context(self):
        cfg = replace(self.cfg, harness=replace(self.cfg.harness, max_stdout_chars=17))
        self.assertNotEqual(cfg.harness, self.cfg.harness)
        with self.assertRaisesRegex(ValueError, 'settings changed'):
            restored_context(self.runtime, cfg, self.task, capsule=self.capsule,
                             manifest_sha256=self.receipt['manifest_sha256'])

    def test_capture_settings_come_from_the_active_context(self):
        record = copy.deepcopy(self.record)
        del record['episode_time_limit_seconds']
        del record['continuation_settings']
        ctx = SimpleNamespace(docker=self.manager, budget=self.cfg.budget, harness=self.cfg.harness,
                              llm_calls_used=4, tool_calls_used=3, agent_start_time=1.0, agent_end_time=None)
        with patch('recovery_correction.capture_wire_boundary', return_value={'captured': True}) as capture_hook:
            result = capture_correction_boundary(ctx, self.client, self.directory/'unused-capture',
                                                  record=record, bindings={'scope': 'fixture'})
            self.assertTrue(result['captured'])
            saved = capture_hook.call_args.kwargs['record']
            self.assertEqual(saved['episode_time_limit_seconds'], 480)
            self.assertEqual(saved['continuation_settings'], self.record['continuation_settings'])
            self.assertNotIn('episode_time_limit_seconds', record)
            ctx.llm_calls_used = 5
            with self.assertRaisesRegex(ValueError, 'active context'):
                capture_correction_boundary(ctx, self.client, self.directory/'unused-capture',
                                            record=record, bindings={})
            self.assertEqual(capture_hook.call_count, 1)

    def test_get_status_uses_saved_budget_without_consuming_a_tool_call(self):
        _, _, result = self.execute(self.response('get_status', {}))
        self.assertTrue(result['verification']['execution_verified'])
        self.assertEqual(result['budget']['tool_calls_used'], 3)
        self.assertLessEqual(result['observation']['time_seconds_remaining'], 200)
        self.assertEqual(result['observation']['max_tool_calls'], 36)

    def test_submit_patch_records_capture_only_and_no_repair_success(self):
        _, _, result = self.execute(self.response('submit_patch', {}))
        self.assertTrue(result['verification']['execution_verified'])
        self.assertFalse(result['verification']['final_repair_verified'])
        self.assertEqual(result['budget']['tool_calls_used'], 3)

    def test_continuation_rejects_changed_action_or_original_request(self):
        action, _, result = self.execute()
        changed = copy.deepcopy(action)
        changed['id'] = 'different'
        with self.assertRaises(ValueError):
            continuation_payload(self.payload, changed, result)
        payload = copy.deepcopy(self.payload)
        payload['temperature'] = 0.7
        with self.assertRaises(ValueError):
            continuation_payload(payload, action, result)


class IntegratedCorrectionTests(unittest.TestCase):
    def test_provider_boundary_snapshot_restore_correction_and_complete_request(self):
        import httpx
        from google.adk.agents import LlmAgent
        from google.adk.models.lite_llm import LiteLlm
        from recovery_prepared_runtime import PreparedContainerManager, isolated_function
        from recovery_provider import RecoveryProvider
        from recovery_runner_v2 import collect_agent
        from test_recovery_wire import completion, FixtureStream
        capsule_fixture.CapsuleTests.setUp(self)
        manager = capsule_fixture.FixtureManager(self.container, owner='fixture-owner',
            task_id='synthetic_prepared', image_id=self.container.attrs['Image'], root=str(self.root),
            base_commit=self.commit, expected_config_sha256=PreparedContainerManager.config_sha256(self.container.attrs))
        cfg = EvalConfig(tasks_path=self.directory/'tasks.jsonl', snapshots_dir=self.directory,
            results_dir=self.directory/'results', submission_dir=self.directory, models=ModelRegistry(),
            sandbox='subprocess', timeout_seconds=300, max_tool_calls=36, max_turns=80,
            max_time_minutes=8, display_mode='quiet', graph_dir=str(self.directory/'graphs'),
            embeddings_dir=str(self.directory/'embeddings'))
        task = Task(instance_id='synthetic_prepared', repo='test/mock_repo_prepared',
                    base_commit=self.commit, problem_statement='Synthetic full correction only.')
        sources = {module.__name__: digest(Path(module.__file__).read_bytes())
                   for module in (agent_runner, context, workspace, execution, base)}
        class WireRuntime(PreparedRuntime):
            def bind_runner(self, original, config, task):
                runner = super().bind_runner(original, config, task)
                def compile_fixture(**kwargs):
                    return LlmAgent(name='fixture', model=LiteLlm(model='openai/fixture'),
                        tools=list(kwargs['tool_registry'].values()), instruction='CPU fixture')
                return isolated_function(runner, {'compile_submission': compile_fixture})
        calls = []
        async def handler(request):
            calls.append(request.content)
            return httpx.Response(200, stream=FixtureStream(encode(completion())),
                                  headers={'Content-Type': 'application/json'})
        async def save(ctx, record):
            return capture_correction_boundary(ctx, self.client, self.capsule, record=record,
                bindings={'scope': 'synthetic-only'}, max_image_bytes=16*1024*1024, minimum_free_bytes=0)
        async def run():
            async with RecoveryProvider(endpoint='http://fixture.invalid/v1/chat/completions',
                    model='openai/fixture', api_key='FIXTURE_SECRET_NEVER_PERSIST',
                    destination=self.directory/'wire', timeout_seconds=30,
                    inner_transport=httpx.MockTransport(handler)) as provider:
                captured = await collect_agent(manager, cfg, task, self.directory/'never-extracted.tar',
                    on_boundary=save, expected_runner_sha256=sources[agent_runner.__name__],
                    provider=provider, prepared_runtime=WireRuntime(manager, expected_sources=sources))
            self.assertTrue(provider.client.is_closed())
            return captured
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request',
                          side_effect=AssertionError('Real network forbidden')):
            captured = asyncio.run(run())
        self.assertEqual(captured['stop_reason'], 'WIRE_BOUNDARY_CAPTURED_NOT_SENT')
        self.assertEqual(len(calls), 1)
        self.assertEqual(captured['serialized_requests'], 2)
        self.assertTrue(self.container.removed)
        manifest_sha256 = captured['capture_receipt']['manifest_sha256']
        original_create = self.client.containers.create
        def create(*args, **kwargs):
            value = original_create(*args, **kwargs)
            value.__class__ = MappedContainer
            return value
        self.client.containers.create = create
        resumed, _ = restore(self.client, self.capsule, self.directory/'restore-integrated',
            expected_manifest_sha256=manifest_sha256, owner='resumed',
            manager_type=capsule_fixture.FixtureManager)
        self.addCleanup(lambda: None if resumed.closed else resumed.stop(resumed.container.id))
        ctx, tools, budget = restored_context(PreparedRuntime(resumed, expected_sources=sources),
            cfg, task, capsule=self.capsule, manifest_sha256=manifest_sha256)
        self.assertEqual(ctx.llm_calls_used, 1)
        payload = ctx.recovery_boundary['payload']
        raw = encode({'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {
            'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'correct-once', 'type': 'function',
                'function': {'name': 'edit_file', 'arguments': json.dumps({
                    'filepath': 'source.py', 'old_string': 'initial = True', 'new_string': 'corrected = True'})}}]}}]})
        action = one_action(raw, tools=tools, payload=payload)
        rendered = render_correction(load_tokenizer(), payload, action)
        result = asyncio.run(execute_correction(ctx, tools, budget, action, self.directory/'action-integrated',
            rendered=rendered, raw_teacher_response=raw, capsule_manifest_sha256=manifest_sha256))
        self.assertEqual(result['state'], 'CORRECTION_EXECUTED')
        self.assertTrue(result['verification']['effect_verified'])
        self.assertFalse(result['verification']['final_repair_verified'])
        self.assertEqual(result['budget']['model_calls_used'], 1)
        self.assertEqual(result['budget']['tool_calls_used'], captured['tool_calls_used']+1)
        self.assertLess(result['budget']['remaining_seconds'],
                        ctx.recovery_boundary['record']['budget_at_capture']['remaining_seconds'])
        self.assertEqual((resumed.container.root/'source.py').read_text(), 'corrected = True\n')
        self.assertEqual((self.root/'source.py').read_text(), 'initial = True\n')
        next_request = continuation_payload(payload, action, result)
        self.assertEqual(next_request['messages'][:-2], payload['messages'])
        self.assertEqual(next_request['messages'][-1]['tool_call_id'], 'correct-once')
        self.assertEqual(len(calls), 1)  # Preparing the request cannot spend another model call.
        self.assertFalse(any(b'FIXTURE_SECRET_NEVER_PERSIST' in path.read_bytes()
                             for path in self.capsule.iterdir() if path.is_file()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
