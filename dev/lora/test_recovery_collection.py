"""Installed runner -> real client stack -> capsule, with no inference/network."""
import os
os.environ.update(OTEL_SDK_DISABLED='true',LITELLM_LOCAL_MODEL_COST_MAP='true',CUDA_VISIBLE_DEVICES='')
import asyncio
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from adk_submission import ModelRegistry
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.genai import types
from swegemma.config import EvalConfig
from swegemma.models import Task
from swegemma.harness import agent_runner

import recovery_capsule
from recovery_provider import RecoveryProvider
from recovery_runner import collect_agent
from test_recovery_runner import FakeSandbox
from test_recovery_wire import completion, FixtureStream


class CollectionTests(unittest.TestCase):
    def fixture(self, *, save_fails=False, wrong_model=False, tamper_wire=False):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            workspace=root/'workspace'
            workspace.mkdir()
            (workspace/'sample.py').write_text('original\n')
            (workspace/'.git').mkdir()
            (workspace/'.git/HEAD').write_text('ref: refs/heads/fixture\n')
            (workspace/'repro.py').write_text('print("earlier agent scratch work")\n')
            cfg=EvalConfig(tasks_path=root/'tasks.jsonl',snapshots_dir=root,results_dir=root/'results',
                submission_dir=root,models=ModelRegistry(),sandbox='subprocess',timeout_seconds=300,
                max_tool_calls=36,max_turns=80,max_time_minutes=8,display_mode='quiet',
                graph_dir=str(root/'graphs'),embeddings_dir=str(root/'embeddings'))
            task=Task(instance_id='synthetic_recovery',repo='test/mock_repo',base_commit='123456',
                      problem_statement='Synthetic tool error fixture only')
            def edit_file(filepath:str,old_string:str,new_string:str)->dict:
                """Malformed fixture call must be rejected before execution."""
                raise AssertionError('Malformed edit ran')
            model=LiteLlm(model='openai/wrong' if wrong_model else 'openai/fixture')
            agent=LlmAgent(name='fixture',model=model,tools=[edit_file],instruction='CPU fixture',
                generate_content_config=types.GenerateContentConfig(temperature=0.2,max_output_tokens=8192))
            manager=FakeSandbox()
            upstream=[]
            async def handler(request):
                upstream.append(request.content)
                return httpx.Response(200,stream=FixtureStream(json.dumps(completion()).encode()),
                                      headers={'Content-Type':'application/json'})
            snapshots=[]
            async def save(context,record):
                self.assertEqual(manager.stopped,[])
                self.assertEqual(context.container_id,'synthetic-sandbox')
                wire=record['wire_capture']
                request=Path(wire['request_path']).read_bytes()
                self.assertEqual(hashlib.sha256(request).hexdigest(),wire['request_sha256'])
                self.assertFalse(wire['next_request_sent'])
                if save_fails:
                    raise OSError('Synthetic full destination')
                if tamper_wire:
                    Path(wire['previous_request_path']).write_bytes(b'{}')
                receipt=recovery_capsule.capture_wire_boundary(workspace,root/'capsule',record=record,
                    bindings={'task':'synthetic-only',
                              'provider_reported_tokens':'synthetic','provider_requests_sent':wire['provider_requests_sent']},
                    quiescence_receipt={'kind':'single-threaded-scripted-fixture','live_container_freeze':False})
                snapshots.append(receipt)
                return receipt
            noop=lambda *args,**kwargs:None
            replacements={name:noop for name in ['setup_container_wheels','extract_snapshot','setup_git_exclude',
                'install_editable_package','install_test_dependencies','setup_workspace_test_config','setup_baseline_commit']}
            replacements['compile_submission']=lambda **kwargs:agent
            expected=hashlib.sha256(Path(agent_runner.__file__).read_bytes()).hexdigest()
            async def execute():
                async with RecoveryProvider(endpoint='http://fixture.invalid/v1/chat/completions',
                    model='openai/fixture',api_key='FIXTURE_SECRET_MUST_NOT_BE_SAVED',destination=root/'wire',
                    timeout_seconds=30,inner_transport=httpx.MockTransport(handler)) as provider:
                    with patch.dict(agent_runner.__dict__,replacements):
                        result=await collect_agent(manager,cfg,task,root/'synthetic.tgz',
                            expected_runner_sha256=expected,on_boundary=save,provider=provider)
                    return result,provider
            with patch.object(httpx.AsyncHTTPTransport,'handle_async_request',side_effect=AssertionError('Network forbidden')), \
                 patch.object(httpx.HTTPTransport,'handle_request',side_effect=AssertionError('Network forbidden')):
                result,provider=asyncio.run(execute())
            self.assertTrue(provider.client.is_closed())
            self.assertEqual(manager.started,manager.stopped)
            self.assertFalse(any('git add -N' in command for command in manager.commands))
            self.assertFalse(any(b'FIXTURE_SECRET_MUST_NOT_BE_SAVED' in path.read_bytes()
                                 for path in root.rglob('*') if path.is_file()))
            restored=None
            if snapshots:
                (workspace/'sample.py').write_text('later state\n')
                restored=recovery_capsule.restore(root/'capsule',root/'restored',
                    expected_manifest_sha256=snapshots[0]['manifest_sha256'])
                self.assertEqual((root/'restored/sample.py').read_text(),'original\n')
                self.assertTrue((root/'restored/.git/HEAD').is_file())
                self.assertTrue((root/'restored/repro.py').is_file())
                self.assertEqual((root/'capsule/previous-request-body.bin').read_bytes(),upstream[0])
            return result,upstream,snapshots,restored

    def test_full_synthetic_boundary_restores_state_and_preserves_sampling(self):
        result,upstream,snapshots,restored=self.fixture()
        self.assertEqual(result['stop_reason'],'WIRE_BOUNDARY_CAPTURED_NOT_SENT')
        self.assertEqual(result['model_calls_used'],1)
        self.assertEqual(result['tool_calls_used'],0)
        self.assertEqual(result['provider_requests_sent'],1)
        self.assertEqual(result['serialized_requests'],2)
        self.assertTrue(result['provider_sdk_retry_policy_verified'])
        self.assertTrue(result['provider_reported_token_capture_completed'])
        self.assertTrue(result['agent_clock_stopped'])
        self.assertEqual(len(snapshots),1)
        payload=json.loads(upstream[0])
        self.assertEqual(payload['temperature'],0.2)
        self.assertEqual(payload['max_completion_tokens'],8192)
        self.assertTrue(payload['return_token_ids'])
        messages=json.loads(restored['request_body'])['messages']
        self.assertEqual(messages[-1]['role'],'tool')
        self.assertIn('mandatory input parameters',messages[-1]['content'])

    def test_snapshot_failure_stops_and_cleans_up_without_second_upstream_call(self):
        result,upstream,snapshots,restored=self.fixture(save_fails=True)
        self.assertEqual(result['stop_reason'],'WIRE_CAPTURE_FAILED:OSError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(result['serialized_requests'],2)
        self.assertEqual(snapshots,[])
        self.assertTrue(result['agent_clock_stopped'])

    def test_mismatched_compiled_model_is_rejected_before_network(self):
        result,upstream,snapshots,restored=self.fixture(wrong_model=True)
        self.assertEqual(result['state'],'BASE_RUN_ENDED_WITHOUT_CAPTURE')
        self.assertIn('Expected one freshly compiled',result['agent_error'])
        self.assertEqual(upstream,[])
        self.assertEqual(snapshots,[])

    def test_transport_file_change_rejects_capsule_and_stops_without_retry(self):
        result,upstream,snapshots,restored=self.fixture(tamper_wire=True)
        self.assertEqual(result['stop_reason'],'WIRE_CAPTURE_FAILED:ValueError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(snapshots,[])


if __name__=='__main__':
    unittest.main(verbosity=2)
