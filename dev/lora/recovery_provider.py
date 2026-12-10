"""One explicit OpenAI-compatible collection client; no fallback or retry path."""
import copy

import httpx
from openai import AsyncOpenAI
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from recovery_boundary import BoundaryStopped
from recovery_wire import RecoveryWireTransport


class RecoveryProvider:
    def __init__(self, *, endpoint, model, api_key, destination, timeout_seconds, inner_transport):
        if not model.startswith('openai/') or not model.removeprefix('openai/'):
            raise ValueError('Collection requires an explicitly bound OpenAI-compatible model')
        if not isinstance(timeout_seconds, (int,float)) or not 0 < timeout_seconds <= 600:
            raise ValueError('Explicit finite request timeout required')
        self.model = model
        self.bound = False
        self.capture_bound = False
        self.active = False
        self.transport = RecoveryWireTransport(inner=inner_transport,destination=destination,
            endpoint=endpoint,on_boundary=self.unbound_capture)
        self.http_client = httpx.AsyncClient(transport=self.transport,trust_env=False,
            follow_redirects=False,headers={'Accept-Encoding':'identity'},timeout=timeout_seconds)
        self.client = AsyncOpenAI(api_key=api_key,base_url=endpoint.rsplit('/',2)[0]+'/',
            http_client=self.http_client,max_retries=0,timeout=timeout_seconds)

    async def unbound_capture(self, evidence):
        raise BoundaryStopped('PROVIDER_CAPTURE_CALLBACK_NOT_BOUND')

    def bind_capture(self, callback):
        if not self.active or self.capture_bound or self.transport.attempts:
            raise ValueError('Provider capture must be bound once before execution')
        self.transport.on_boundary = callback
        self.capture_bound = True

    def bind_agent(self, agent):
        if (not self.active or not self.capture_bound or self.bound
                or not isinstance(agent,LlmAgent) or agent.sub_agents
                or not isinstance(agent.model,LiteLlm) or agent.model.model != self.model):
            raise ValueError('Expected one freshly compiled matching LiteLlm root agent')
        arguments = dict(agent.model._additional_args)
        if any(key in arguments for key in ('client','llm_client','router','fallbacks')):
            raise ValueError('Preexisting client or fallback requires separate admission')
        if arguments.get('custom_llm_provider','openai') != 'openai':
            raise ValueError('Provider differs from the collection binding')
        # The compiled agent keeps its sampling. Only transport and evidence flags change.
        for key in ('api_key','api_base','base_url','headers','extra_headers'):
            arguments.pop(key,None)
        extra = copy.deepcopy(arguments.get('extra_body') or {})
        if not isinstance(extra,dict):
            raise ValueError('Unexpected provider extra_body')
        extra['return_token_ids'] = True
        arguments.update(client=self.client,num_retries=0,max_retries=0,extra_body=extra)
        agent.model = LiteLlm(model=self.model,**arguments)
        self.bound = True
        return agent

    async def __aenter__(self):
        if self.active or self.client.is_closed():
            raise ValueError('Provider is not reusable')
        self.active = True
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.active = False
        await self.client.close()
