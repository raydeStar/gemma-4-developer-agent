"""On-policy client binding and exact HTTP capture; this module cannot launch a campaign.

Only the existing low-level byte recorder is reused. The caller supplies a freshly
compiled learner, frozen identities, an explicit transport, and the final verifier.
Live fidelity and resource approval remain campaign admission requirements.
"""
import copy
import inspect
import json
from pathlib import Path

import httpx
from openai import AsyncOpenAI
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm

from onpolicy_artifacts import digest
from recovery_wire import RecoveryWireTransport


class OnPolicyProvider:
    def __init__(self, *, endpoint, identity, tools_path, evidence_root, destination,
                 api_key, timeout_seconds, inner_transport):
        self.identity = copy.deepcopy(identity)
        if set(identity) != {'model', 'bundle_sha256', 'runtime_sha256', 'tools_sha256'}:
            raise ValueError('A complete frozen learner identity is required')
        if not all(isinstance(v, str) and v for v in identity.values()) or identity['model'].startswith('openai/'):
            raise ValueError('Identity must use the exact served model alias')
        if not isinstance(timeout_seconds, (int, float)) or not 0 < timeout_seconds <= 600:
            raise ValueError('A bounded request timeout is required')
        tools_body = Path(tools_path).read_bytes()
        if digest(tools_body) != identity['tools_sha256'] or not isinstance(json.loads(tools_body), list):
            raise ValueError('Frozen tools file differs from identity')
        self.root, self.destination = Path(evidence_root).resolve(), Path(destination).resolve()
        if not self.destination.is_relative_to(self.root):
            raise ValueError('Capture must stay within evidence root')
        self.transport = RecoveryWireTransport(inner=inner_transport, destination=self.destination,
                                               endpoint=endpoint, on_boundary=self._forbidden_boundary)
        with (self.destination / 'tools.json').open('xb') as out:
            out.write(tools_body)
        self.http_client = httpx.AsyncClient(transport=self.transport, trust_env=False, follow_redirects=False,
                                            headers={'Accept-Encoding': 'identity'}, timeout=timeout_seconds)
        self.client = AsyncOpenAI(api_key=api_key, base_url=endpoint.rsplit('/', 2)[0] + '/',
                                  http_client=self.http_client, max_retries=0, timeout=timeout_seconds)
        self.active = self.bound = self.sealed = False

    async def _forbidden_boundary(self, evidence):
        raise RuntimeError('On-policy capture does not support correction boundaries')

    async def bind_agent(self, agent, check_compiled_identity):
        if (not self.active or self.bound or not isinstance(agent, LlmAgent) or agent.sub_agents
                or not isinstance(agent.model, LiteLlm)
                or agent.model.model != 'openai/' + self.identity['model']):
            raise ValueError('Expected one fresh, matching compiled learner')
        checked = check_compiled_identity(agent)
        if inspect.isawaitable(checked):
            await checked
        arguments = dict(agent.model._additional_args)
        if any(k in arguments for k in ('client', 'llm_client', 'router', 'fallbacks')):
            raise ValueError('Unexpected preexisting client or fallback')
        if arguments.get('custom_llm_provider', 'openai') != 'openai':
            raise ValueError('Expected the frozen OpenAI-compatible engine')
        for key in ('api_key', 'api_base', 'base_url', 'headers', 'extra_headers'):
            arguments.pop(key, None)
        extra = copy.deepcopy(arguments.get('extra_body') or {})
        if not isinstance(extra, dict):
            raise ValueError('Unexpected provider extra body')
        extra['return_token_ids'] = True
        arguments.update(client=self.client, num_retries=0, max_retries=0, extra_body=extra)
        agent.model = LiteLlm(model='openai/' + self.identity['model'], **arguments)
        self.bound = True
        return agent

    async def __aenter__(self):
        if self.active or self.client.is_closed():
            raise ValueError('Capture client cannot be reused')
        self.active = True
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        self.active = False
        await self.client.close()

    def seal(self, *, task, attempt, episode_finished):
        """Keep incomplete calls visible; a partial episode never becomes a training pass."""
        if self.active or not self.client.is_closed() or self.sealed:
            raise ValueError('Seal once after the provider has closed')
        calls = []
        complete = bool(self.bound and episode_finished and self.transport.attempts and not self.transport.stopped)
        for row in self.transport.attempts:
            directory = self.destination / f'{row["index"]:04d}'
            call = {'index': row['index']}
            complete = complete and row['state'] == 'PROVIDER_RESPONSE_CAPTURED'
            for kind in ('request', 'response', 'receipt'):
                path = directory / (kind + '.json')
                if path.is_file():
                    call[kind] = {'path': str(path.relative_to(self.root)), 'sha256': digest(path.read_bytes())}
                else:
                    complete = False
            calls.append(call)
        tools_path = self.destination / 'tools.json'
        manifest = {'state': 'COMPLETE' if complete else 'INCOMPLETE', 'identity': self.identity,
                    'task': task, 'attempt': attempt, 'calls': calls,
                    'tools': {'path': str(tools_path.relative_to(self.root)), 'sha256': digest(tools_path.read_bytes())},
                    'headers_saved': False, 'upstream_requests': self.transport.upstream_requests,
                    'automatic_retries': 0, 'live_fidelity_verified': False}
        path = self.destination / 'manifest.json'
        with path.open('x') as out:
            json.dump(manifest, out, indent=2)
        self.sealed = True
        return {'path': str(path.relative_to(self.root)), 'sha256': digest(path.read_bytes()),
                'complete': complete, 'origin': 'exact_request_response',
                'assistant_model': self.identity['model'], 'tools_sha256': self.identity['tools_sha256']}
