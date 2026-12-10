"""Pinned ADK/LiteLLM/OpenAI integration, scripted HTTP and no real network."""
import os
os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from openai import AsyncOpenAI
from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from adk_eval_core.plugins import ModelRetryPlugin
from swegemma.harness.agent_runner import ToolErrorPlugin

from recovery_boundary import BoundaryStopped, RecoveryBoundaryPlugin
from recovery_wire import RecoveryWireTransport, body_hash, response_tokens


class FixtureStream(httpx.AsyncByteStream):
    def __init__(self, body):
        self.body = body
    async def __aiter__(self):
        midpoint = len(self.body)//2
        yield self.body[:midpoint]
        yield self.body[midpoint:]


def completion():
    return {'id':'fixture-response','object':'chat.completion','created':0,'model':'fixture',
        'prompt_token_ids':[1,2,3], 'usage':{'prompt_tokens':3,'completion_tokens':2,'total_tokens':5},
        'choices':[{'index':0,'finish_reason':'tool_calls','token_ids':[4,5],
            'message':{'role':'assistant','content':None, 'tool_calls':[{
                'id':'fixture-call','type':'function','function':{'name':'edit_file',
                    'arguments':json.dumps({'filepath':'sample.py','new_string':'fixed'})}}]}}]}


class WireTests(unittest.TestCase):
    def fixture(self, *, status=200, missing_tokens=False, save_fails=False, usage_mismatch=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            upstream, captured = [], []
            response = completion()
            if missing_tokens:
                response.pop('prompt_token_ids')
            if usage_mismatch:
                response['usage']['completion_tokens'] = 123
            response_body = json.dumps(response, separators=(',',':')).encode()
            async def provider(request):
                upstream.append(request.content)
                return httpx.Response(status, stream=FixtureStream(response_body),
                                      headers={'Content-Type':'application/json'})
            async def save(evidence):
                captured.append(evidence)
                if save_fails:
                    raise OSError('Synthetic save failure')
                return {'state':'SYNTHETIC_BYTES_RETAINED','workspace_snapshot':False}
            transport = RecoveryWireTransport(inner=httpx.MockTransport(provider), destination=root/'wire',
                endpoint='http://fixture.invalid/v1/chat/completions', on_boundary=save)
            async def arm(record):
                transport.arm(record)
            boundary = RecoveryBoundaryPlugin(budget=lambda:{'remaining_calls':79,'remaining_seconds':470},
                save_boundary=arm, defer_to_transport=True)
            def edit_file(filepath:str,old_string:str,new_string:str)->dict:
                """This fixture must reject the missing argument before execution."""
                raise AssertionError('Malformed edit executed')
            async def execute():
                async with httpx.AsyncClient(transport=transport,headers={'Accept-Encoding':'identity'}) as http_client:
                    client = AsyncOpenAI(api_key='FIXTURE_SECRET_MUST_NOT_BE_SAVED',
                        base_url='http://fixture.invalid/v1',http_client=http_client,max_retries=0)
                    model = LiteLlm(model='openai/fixture',client=client,num_retries=0,max_retries=0,
                                    extra_body={'return_token_ids':True})
                    app = App(name='wire_fixture',root_agent=LlmAgent(name='fixture',model=model,
                              tools=[edit_file],instruction='Synthetic fixture only'),
                              plugins=[boundary,ModelRetryPlugin(max_retries=0),ToolErrorPlugin()])
                    sessions=InMemorySessionService()
                    session=await sessions.create_session(app_name=app.name,user_id='fixture-user')
                    runner=Runner(app=app,session_service=sessions)
                    try:
                        async for _ in runner.run_async(user_id='fixture-user',session_id=session.id,
                            new_message=types.Content(role='user',parts=[types.Part(text='CPU fixture only')])):
                            pass
                    except BoundaryStopped as stopped:
                        return str(stopped)
                    finally:
                        await runner.close()
                    raise AssertionError('Collection did not stop')
            with patch.object(httpx.AsyncHTTPTransport,'handle_async_request',
                              side_effect=AssertionError('Real network forbidden')), \
                 patch.object(httpx.HTTPTransport,'handle_request',
                              side_effect=AssertionError('Real network forbidden')):
                reason=asyncio.run(execute())
            files={str(path.relative_to(root)):path.read_bytes() for path in root.rglob('*') if path.is_file()}
            self.assertFalse(any(b'FIXTURE_SECRET_MUST_NOT_BE_SAVED' in body for body in files.values()))
            return reason,upstream,captured,transport,files,response_body

    def test_real_stack_retains_raw_response_and_unsent_recovery_request(self):
        reason,upstream,captured,transport,files,response_body=self.fixture()
        self.assertEqual(reason,'WIRE_BOUNDARY_CAPTURED_NOT_SENT')
        self.assertEqual(len(upstream),1)
        self.assertEqual(transport.upstream_requests,1)
        self.assertEqual(len(transport.attempts),2)
        self.assertEqual(len(captured),1)
        self.assertEqual(files['wire/0001/request.json'],upstream[0])
        self.assertEqual(files['wire/0001/response.json'],response_body)
        self.assertEqual(files['wire/0002/request.json'],captured[0]['request_body'])
        first=json.loads(files['wire/0001/receipt.json'])
        second=json.loads(files['wire/0002/receipt.json'])
        self.assertEqual(first['response_sha256'],body_hash(response_body))
        self.assertEqual(first['prompt_tokens'],3)
        self.assertEqual(first['completion_tokens'],2)
        self.assertFalse(second['sent_upstream'])
        messages=json.loads(captured[0]['request_body'])['messages']
        errors=[m for m in messages if m['role']=='tool']
        self.assertEqual(len(errors),1)
        self.assertEqual(errors[0]['tool_call_id'],'fixture-call')
        self.assertIn('mandatory input parameters',errors[0]['content'])
        self.assertNotIn('wire/0002/response.json',files)

    def test_http_failure_preserved_without_retry(self):
        reason,upstream,captured,transport,files,response_body=self.fixture(status=500)
        self.assertEqual(reason,'WIRE_CAPTURE_FAILED:ValueError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(captured,[])
        self.assertEqual(files['wire/0001/response.json'],response_body)
        self.assertEqual(transport.attempts[0]['http_status'],500)

    def test_missing_token_evidence_stops_before_a_tool_can_execute(self):
        reason,upstream,captured,transport,files,_=self.fixture(missing_tokens=True)
        self.assertEqual(reason,'WIRE_CAPTURE_FAILED:ValueError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(captured,[])
        self.assertEqual(len(transport.attempts),1)

    def test_token_count_mismatch_is_not_silently_accepted(self):
        reason,upstream,captured,transport,files,_=self.fixture(usage_mismatch=True)
        self.assertEqual(reason,'WIRE_CAPTURE_FAILED:ValueError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(captured,[])

    def test_failed_boundary_save_still_sends_no_second_request(self):
        reason,upstream,captured,transport,files,_=self.fixture(save_fails=True)
        self.assertEqual(reason,'WIRE_CAPTURE_FAILED:OSError')
        self.assertEqual(len(upstream),1)
        self.assertEqual(len(captured),1)
        self.assertFalse(transport.attempts[-1]['sent_upstream'])
        self.assertIn('wire/0002/request.json',files)

    def test_implicit_or_noninteger_token_evidence_rejected(self):
        for tokens in (None,[True],[-1],['4']):
            response=completion()
            response['choices'][0]['token_ids']=tokens
            with self.assertRaises(ValueError):
                response_tokens(response)


if __name__=='__main__':
    unittest.main(verbosity=2)
