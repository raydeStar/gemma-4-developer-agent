"""Real pinned ADK callbacks with scripted outputs; zero inference or network."""
import os
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from adk_eval_core.plugins import ModelRetryPlugin
from swegemma.harness.agent_runner import ToolErrorPlugin
from swegemma.edit import apply_replacement
from swegemma.tools.workspace import error_response, parse_tool_response

from recovery_boundary import BoundaryStopped, RecoveryBoundaryPlugin, no_match_key, edit_failure
import recovery_capsule


class ScriptedLlm(BaseLlm):
    model: str = 'cpu-fixture-only'
    calls: int = 0
    multicall: bool = False
    missing_parameter: bool = False
    search_mode: bool = False

    async def generate_content_async(self, llm_request, stream=False):
        self.calls += 1
        if self.calls > (2 if self.search_mode else 1):
            raise AssertionError('Capture failed to stop before another model request')
        if self.search_mode:
            yield LlmResponse(content=types.Content(role='model', parts=[types.Part(
                function_call=types.FunctionCall(name='run_command', id='search-'+str(self.calls),
                                                args={'command':'rg missing src'}))]))
            return
        args = {'filepath':'sample.py','old_string':'missing','new_string':'corrected'}
        if self.missing_parameter:
            args.pop('old_string')
        calls = [types.Part(function_call=types.FunctionCall(name='edit_file', id='fixture-call-1', args=args))]
        if self.multicall:
            calls.append(types.Part(function_call=types.FunctionCall(name='edit_file', id='fixture-call-2',
                 args={'filepath':'second.py','old_string':'missing','new_string':'corrected'})))
        yield LlmResponse(content=types.Content(role='model', parts=calls))


class BoundaryTests(unittest.TestCase):
    def run_fixture(self, *, calls_left=35, seconds_left=470, multicall=False, save_fails=False,
                    missing_parameter=False, saver=None, search_mode=False):
        saved, executions = [], []
        model = ScriptedLlm(multicall=multicall, missing_parameter=missing_parameter, search_mode=search_mode)
        def edit_file(filepath: str, old_string: str, new_string: str) -> dict:
            """Synthetic exact string edit."""
            executions.append(filepath)
            try:
                apply_replacement('original\n', old_string, new_string, filepath=filepath)
            except ValueError as exc:
                return parse_tool_response(error_response(error_type='FileEditError', error_message=str(exc)))
            raise AssertionError('Fixture should exercise the real harness edit error')
        def run_command(command: str) -> dict:
            """Synthetic search result; executes no shell command."""
            executions.append(command)
            return {'status':'ok','exit_code':1,'stdout':'','stderr':''}
        async def save(record):
            saved.append(record)
            if save_fails:
                raise OSError('Synthetic disk-full condition')
            if saver:
                await saver(record)
        plugin = RecoveryBoundaryPlugin(budget=lambda:{'remaining_calls':calls_left,'remaining_seconds':seconds_left},
                                        save_boundary=save)
        async def execute():
            sessions = InMemorySessionService()
            agent = LlmAgent(name='fixture', model=model, tools=[edit_file,run_command], instruction='CPU fixture')
            app = App(name='recovery_fixture', root_agent=agent,
                      plugins=[plugin, ModelRetryPlugin(), ToolErrorPlugin()])
            runner = Runner(app=app, session_service=sessions)
            session = await sessions.create_session(app_name=app.name,user_id='fixture-user')
            try:
                async for _ in runner.run_async(user_id='fixture-user',session_id=session.id,
                    new_message=types.Content(role='user',parts=[types.Part(text='Synthetic task only')])):
                    pass
            except BoundaryStopped as stopped:
                return str(stopped)
            finally:
                await runner.close()
            raise AssertionError('Fixture completed without a collection stop')
        reason = asyncio.run(execute())
        return reason, saved, executions, model, plugin

    def test_real_adk_pauses_with_error_observation_before_second_model_call(self):
        reason, saved, executions, model, plugin = self.run_fixture()
        self.assertEqual(reason, 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
        self.assertEqual(model.calls, 1)
        self.assertEqual(executions, ['sample.py'])
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['event'], 'EDIT_TARGET_NOT_FOUND_OR_UNIQUE')
        self.assertIn('old_string not found', str(saved[0]['request']))
        self.assertEqual(plugin.active, set())

    def test_late_first_event_is_rejected_without_refill(self):
        reason, saved, executions, model, _ = self.run_fixture(calls_left=11)
        self.assertEqual(reason, 'REJECTED_INSUFFICIENT_REMAINING_BUDGET')
        self.assertEqual(len(saved), 1)
        self.assertEqual(model.calls, 1)

    def test_multicall_stops_before_any_tool_runs(self):
        reason, saved, executions, model, _ = self.run_fixture(multicall=True)
        self.assertEqual(reason, 'UNSUPPORTED_MULTICALL_RESPONSE')
        self.assertEqual(executions, [])
        self.assertEqual(saved, [])
        self.assertEqual(model.calls, 1)

    def test_failed_save_never_resumes_model(self):
        reason, saved, executions, model, _ = self.run_fixture(save_fails=True)
        self.assertEqual(reason, 'BOUNDARY_SAVE_FAILED:OSError')
        self.assertEqual(len(saved), 1)
        self.assertEqual(model.calls, 1)

    def test_search_classifier_keeps_unknown_wrapped_and_piped_commands_out(self):
        explicit = {'exit_code':1,'stdout':'','stderr':''}
        self.assertEqual(no_match_key('run_command',{'command':'rg needle src'},explicit),('rg','needle','src'))
        for command in ['rg needle src | head','bash -c "rg needle src"','rg needle *.py','rg $PATTERN src']:
            self.assertIsNone(no_match_key('run_command',{'command':command},explicit))
        self.assertIsNone(no_match_key('run_command',{'command':'rg needle src'},{'status':'ok','stdout':''}))

    def test_actual_missing_parameter_error_is_captured_without_running_tool(self):
        reason, saved, executions, model, _ = self.run_fixture(missing_parameter=True)
        self.assertEqual(reason, 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
        self.assertEqual(saved[0]['event'], 'MISSING_REQUIRED_ARGUMENT')
        self.assertEqual(executions, [])
        self.assertEqual(model.calls, 1)

    def test_repeated_search_triggers_only_after_second_explicit_no_match(self):
        reason, saved, executions, model, _ = self.run_fixture(search_mode=True)
        self.assertEqual(reason, 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['event'], 'REPEATED_EXPLICIT_NO_MATCH')
        self.assertEqual(saved[0]['tool_result_index'], 2)
        self.assertEqual(model.calls, 2)
        self.assertEqual(executions, ['rg missing src', 'rg missing src'])

    def test_nonunique_error_comes_from_real_harness_replacement(self):
        for count in (2,10,100):
            with self.assertRaises(ValueError) as raised:
                apply_replacement('same\n'*count,'same','new',filepath='fixture.py')
            result = parse_tool_response(error_response(error_type='FileEditError',error_message=str(raised.exception)))
            self.assertEqual(edit_failure('edit_file',{'filepath':'fixture.py'},result), 'EDIT_TARGET_NOT_FOUND_OR_UNIQUE')

    def test_boundary_can_save_and_restore_workspace_and_adk_objects(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            workspace = base/'workspace'
            workspace.mkdir()
            (workspace/'sample.py').write_text('original\n')
            receipts = []
            async def saver(record):
                receipts.append(recovery_capsule.capture(workspace, base/'capsule',
                    request_body=recovery_capsule.encode(record['request']),
                    response_body=recovery_capsule.encode(record['response']),
                    conversation_body=recovery_capsule.encode(record['request']['contents']),
                    bindings={'task':'synthetic-only','request_representation':record['request_representation']},
                    quiescence_receipt={'kind':'single-threaded-scripted-fixture'}))
            reason, saved, executions, model, _ = self.run_fixture(saver=saver)
            self.assertEqual(reason, 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE')
            (workspace/'sample.py').write_text('later state must not leak\n')
            restored = recovery_capsule.restore(base/'capsule', base/'restored',
                expected_manifest_sha256=receipts[0]['manifest_sha256'])
            self.assertEqual((base/'restored/sample.py').read_text(), 'original\n')
            self.assertEqual(json.loads(restored['request_body']), saved[0]['request'])
            self.assertEqual(model.calls, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
