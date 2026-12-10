"""Resume the installed agent loop from one correction, without fresh budgets.

This is a caller-admitted integration primitive, not a collection launch CLI.
No installed module is mutated. Provider transport has no retry or redirect.
"""
import ast
import copy
from dataclasses import asdict, replace
import inspect
from pathlib import Path
import shlex
import textwrap
from types import SimpleNamespace

import httpx
from openai import AsyncOpenAI

from recovery_container_capsule import encode, file_binding, write_new
from recovery_correction import continuation_payload, strict_json
from recovery_prepared_runtime import PreparedRuntime, RuntimeStateLost, digest
from recovery_provider import RecoveryProvider
from recovery_wire import response_tokens


class ContinuationStopped(BaseException):
    """An uncertain provider/action outcome cannot enter a retry handler."""


def comparable(payload):
    """Canonicalize argument JSON only; keep prompt/tool-result text exact."""
    value = copy.deepcopy(payload)
    for message in value.get('messages', []):
        if message.get('tool_calls'):
            if message.get('content') in (None, ''):
                message['content'] = ''
            for call in message['tool_calls']:
                arguments = call.get('function', {}).get('arguments')
                if isinstance(arguments, str):
                    call['function']['arguments'] = strict_json(arguments)
    return value


class ContinuationWire(httpx.AsyncBaseTransport):
    def __init__(self, *, inner, endpoint, destination, ctx, budget, first_payload,
                 max_body_bytes=16*1024*1024):
        url = httpx.URL(endpoint)
        if (url.scheme not in ('http', 'https') or not url.host or url.query or url.userinfo
                or url.fragment or not url.path.endswith('/chat/completions')):
            raise ValueError('Explicit credential-free chat endpoint required')
        self.inner, self.endpoint = inner, url
        self.destination = Path(destination)
        self.destination.mkdir(parents=True, exist_ok=False)
        self.ctx, self.budget = ctx, budget
        self.first = comparable(first_payload)
        self.settings = {key: value for key, value in self.first.items() if key != 'messages'}
        self.previous_messages = self.first['messages']
        self.initial_calls = budget.calls_used
        self.attempts = []
        self.physical_requests = 0
        self.busy = self.stopped = False
        self.max_body_bytes = max_body_bytes

    def assert_counts(self):
        expected = self.initial_calls + self.physical_requests
        if self.ctx.llm_calls_used != expected or self.budget.calls_used != expected:
            raise ContinuationStopped('CONTINUATION_MODEL_COUNTER_DRIFT')

    async def handle_async_request(self, request):
        if self.busy or self.stopped:
            raise ContinuationStopped('CONTINUATION_ALREADY_STOPPED_OR_CONCURRENT')
        self.busy = True
        directory = self.destination/f'{len(self.attempts)+1:04d}'
        directory.mkdir(exist_ok=False)
        receipt = {'state': 'STARTED', 'headers_saved': False, 'request_issued': False,
                   'remote_execution_known': False}
        self.attempts.append(receipt)
        try:
            self.assert_counts()
            if request.method != 'POST' or request.url != self.endpoint:
                raise ValueError('Continuation endpoint changed')
            body = await request.aread()
            if len(body) > self.max_body_bytes:
                raise ValueError('Request body exceeds bound')
            write_new(directory/'request.bin', body)
            receipt['request_sha256'] = digest(body)
            payload = comparable(strict_json(body))
            if (payload.get('stream', False) is not False or payload.get('n', 1) != 1
                    or payload.get('return_token_ids') is not True
                    or request.headers.get('Accept-Encoding', '').lower() != 'identity'):
                raise ValueError('Nonstream single-choice identity token capture required')
            if {key: value for key, value in payload.items() if key != 'messages'} != self.settings:
                raise ValueError('Captured provider settings changed')
            if self.physical_requests == 0 and payload != self.first:
                write_new(directory/'expected-first-request.json', encode(self.first))
                raise ValueError('Resumed first request differs from complete captured prefix and correction')
            if payload['messages'][:len(self.previous_messages)] != self.previous_messages:
                raise ValueError('Continuation truncated or changed prior context')
            self.budget.require(model=True)
            # Count the issued request even if the network outcome is unknown.
            write_new(directory/'dispatch-intent.json', encode({
                'physical_index_if_issued': self.physical_requests+1,
                'total_model_calls_if_issued': self.budget.calls_used+1,
                'state': 'DISPATCH_INTENT_NOT_A_SEND_RECEIPT'}))
            self.physical_requests += 1
            self.budget.calls_used += 1
            self.ctx.llm_calls_used += 1
            receipt['request_issued'] = True
            response = await self.inner.handle_async_request(request)
            try:
                if response.is_stream_consumed:
                    response_body = response.content
                else:
                    chunks, size = [], 0
                    async for chunk in response.aiter_raw():
                        size += len(chunk)
                        if size > self.max_body_bytes:
                            raise ValueError('Response body exceeds bound')
                        chunks.append(chunk)
                    response_body = b''.join(chunks)
            finally:
                await response.aclose()
            if len(response_body) > self.max_body_bytes:
                raise ValueError('Response body exceeds bound')
            write_new(directory/'response.bin', response_body)
            receipt.update(http_status=response.status_code, response_sha256=digest(response_body))
            if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('Encoded response not supported')
            if response.status_code != 200:
                raise ValueError('Provider HTTP failure; no retry')
            parsed = strict_json(response_body)
            receipt.update(response_tokens(parsed))
            self.previous_messages = payload['messages']
            receipt.update(state='PROVIDER_RESPONSE_CAPTURED', remote_execution_known=True)
            self.budget.require()
            return httpx.Response(response.status_code, headers=response.headers,
                                  content=response_body, extensions=response.extensions)
        except BaseException as exc:
            self.stopped = True
            receipt.update(state='CONTINUATION_STOPPED_NO_RETRY', error_type=type(exc).__name__)
            # Exceptions from SDKs/transports can contain credentials; retain type only.
            if isinstance(exc, ContinuationStopped):
                raise
            raise ContinuationStopped('CONTINUATION_TRANSPORT_STOP:'+type(exc).__name__) from None
        finally:
            self.busy = False
            try:
                write_new(directory/'receipt.json', encode(receipt))
            except BaseException:
                self.stopped = True
                raise ContinuationStopped('CONTINUATION_RECEIPT_FAILED') from None

    async def aclose(self):
        await self.inner.aclose()


class ContinuationProvider(RecoveryProvider):
    """Reuse the source-bound agent/client binding, with a metered transport."""
    def __init__(self, *, endpoint, model, api_key, destination, timeout_seconds,
                 inner_transport, ctx, budget, first_payload):
        if (not model.startswith('openai/') or not model.removeprefix('openai/')
                or first_payload.get('model') != model.removeprefix('openai/')):
            raise ValueError('Provider model differs from captured request')
        if type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= 600:
            raise ValueError('Explicit finite provider timeout required')
        self.model, self.bound, self.capture_bound, self.active = model, False, True, False
        self.transport = ContinuationWire(inner=inner_transport, endpoint=endpoint, destination=destination,
                                          ctx=ctx, budget=budget, first_payload=first_payload)
        self.http_client = httpx.AsyncClient(transport=self.transport, trust_env=False,
            follow_redirects=False, headers={'Accept-Encoding': 'identity'}, timeout=timeout_seconds)
        self.client = AsyncOpenAI(api_key=api_key, base_url=endpoint.rsplit('/', 2)[0]+'/',
            http_client=self.http_client, max_retries=0, timeout=timeout_seconds)


def resumed_function(original, namespace, *, root, base_commit):
    """Use the installed loop and nudges, with six enumerated resume changes."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(original)))
    replacements = {
        'current_message = user_message': 'current_message = _resume_observation',
        'context.start_agent_session()': '_resume_clock_guard(context)',
        'asyncio.timeout(timeout_sec)': 'asyncio.timeout(_resume_budget.remaining_seconds)',
        'context.llm_calls_used = max(context.llm_calls_used, sess_calls)': '_resume_meter.assert_counts()',
        'context.record_llm_call()': '_resume_meter.assert_counts()',
        'tree_res = await sandbox_exec(docker, sandbox_id, tree_cmd)': 'tree_res = _resume_tree_result',
    }
    counts = {key: 0 for key in replacements}
    literals = {PreparedRuntime.ADD: 'cd '+shlex.quote(root)+' && git add -N .',
                PreparedRuntime.DIFF: 'cd '+shlex.quote(root)+' && git diff --binary '+base_commit}
    found = {key: 0 for key in literals}
    class Rewrite(ast.NodeTransformer):
        def generic_visit(self, node):
            code = ast.unparse(node)
            if code in replacements:
                counts[code] += 1
                replacement = ast.parse(replacements[code]).body[0]
                if isinstance(node, ast.expr):
                    replacement = replacement.value
                return ast.copy_location(replacement, node)
            return super().generic_visit(node)
        def visit_Constant(self, node):
            if isinstance(node.value, str) and node.value in literals:
                found[node.value] += 1
                return ast.copy_location(ast.Constant(literals[node.value]), node)
            return node
    tree = Rewrite().visit(tree)
    if any(count != 1 for count in [*counts.values(), *found.values()]):
        raise ValueError('Installed continuation loop changed: '+str(counts))
    tree.body[0].decorator_list = []
    exec(compile(ast.fix_missing_locations(tree), '<bound-resumed-swegemma>', 'exec'), namespace)
    return namespace[original.__name__]


async def continue_agent(ctx, config, task, budget, correction, *, runtime, provider,
                         destination, expected_runner_sha256):
    """Run the original loop once from a restored/corrected state, then close it."""
    from google.adk.events import Event
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from swegemma.harness import agent_runner
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    if digest(Path(inspect.getsourcefile(agent_runner.run_agent_sandbox)).read_bytes()) != expected_runner_sha256:
        raise ValueError('Installed runner changed')
    if config.context_cache_config is not None or config.events_compaction_config is not None:
        raise ValueError('Cache/compaction continuation needs separately captured state')
    manager = ctx.docker
    first = continuation_payload(ctx.recovery_boundary['payload'], correction['action'], correction)
    if (runtime.manager is not manager or provider.transport.ctx is not ctx
            or provider.transport.budget is not budget or provider.transport.first != comparable(first)
            or not provider.active or budget.started is None or manager.closed or manager.sealed):
        raise ValueError('Continuation is not bound to the running correction context')
    if correction['capsule_manifest_sha256'] != ctx.recovery_boundary['manifest_sha256']:
        raise ValueError('Correction capsule changed')
    record = ctx.recovery_boundary['record']
    if (record['continuation_settings'] != {'budget': asdict(config.budget), 'harness': asdict(config.harness)}
            or (budget.total_calls, budget.total_tools, budget.total_seconds) !=
               (config.budget.turns, config.budget.tool_calls, config.budget.time_minutes*60)
            or budget.calls_used != correction['budget']['model_calls_used']
            or ctx.llm_calls_used != budget.calls_used
            or budget.tools_used != correction['budget']['tool_calls_used']
            or ctx.tool_calls_used != budget.tools_used
            or budget.remaining_seconds > correction['budget']['remaining_seconds']+0.001
            or getattr(ctx, 'recovery_continuation_started', False)):
        raise ValueError('Continuation allowance/settings changed or already consumed')
    ctx.recovery_continuation_started = True
    contents = [types.Content.model_validate(item) for item in record['request']['contents']]
    action = correction['action']
    contents.extend([
        types.Content(role='model', parts=[types.Part(function_call=types.FunctionCall(
            id=action['id'], name=action['name'], args=action['arguments']))]),
        types.Content(role='user', parts=[types.Part(function_response=types.FunctionResponse(
            id=action['id'], name=action['name'], response=correction['observation']))])])
    bound = runtime.bind_runner(agent_runner.run_agent_sandbox, config, task)
    compiler = bound.__globals__['compile_submission']
    retry_factory = bound.__globals__['ModelRetryPlugin']
    box = {}
    def compile_agent(**kwargs):
        agent = provider.bind_agent(compiler(**kwargs))
        box['agent'] = agent
        return agent
    class SeededService(InMemorySessionService):
        async def create_session(self, **kwargs):
            session = await super().create_session(**kwargs)
            # ADK requires a new message for a non-resumable App. Seed up to the
            # teacher action, then supply its real tool observation as that message.
            for index, content in enumerate(contents[:-1]):
                author = 'user' if content.role == 'user' and not any(
                    part.function_response for part in content.parts or []) else box['agent'].name
                event = Event(id=f'restored-prefix-{index}', invocation_id='restored-prefix',
                              author=author, content=content)
                await self.append_event(session, event)
            return session
    def clock_guard(context):
        if context is not ctx or ctx.agent_start_time is None or ctx.agent_end_time is not None:
            raise ContinuationStopped('RESUME_CLOCK_STATE_CHANGED')
        budget.require()
        provider.transport.assert_counts()
    async def existing_start(docker):
        if docker is not manager or manager.closed or not manager.started:
            raise ContinuationStopped('RESTORED_CONTAINER_UNAVAILABLE')
        return manager.container.id
    ctx.record_llm_call = provider.transport.assert_counts
    namespace = dict(bound.__globals__)
    namespace.update(compile_submission=compile_agent, InMemorySessionService=SeededService,
        ModelRetryPlugin=lambda: retry_factory(max_retries=0), sandbox_start=existing_start,
        build_agent_prompt=lambda **kwargs: '', _resume_clock_guard=clock_guard,
        _resume_budget=budget, _resume_meter=provider.transport,
        _resume_tree_result=SimpleNamespace(stdout='', exit_code=0),
        _resume_observation=contents[-1])
    runner = resumed_function(agent_runner.run_agent_sandbox, namespace,
                              root=manager.root, base_commit=manager.base_commit)
    write_new(destination/'start.json', encode({
        'capsule_manifest_sha256': ctx.recovery_boundary['manifest_sha256'],
        'first_request_sha256': digest(encode(first)), 'budget': budget.snapshot(),
        'runner_sha256': expected_runner_sha256, 'harness_retries': 0, 'provider_retries': provider.client.max_retries}))
    event_start = len(manager.events)
    result = {'state': 'CONTINUATION_STARTED', 'training_admission': False, 'final_repair_verified': False}
    try:
        patch, error, trace = await runner(manager, replace(config, results_dir=destination/'harness'),
            task, destination/'never-extracted.tar', context=ctx)
        write_new(destination/'agent.patch', patch.encode())
        result.update(state='CONTINUATION_ENDED', agent_error=error, patch_bytes=len(patch.encode()),
                      patch_sha256=digest(patch.encode()), patch_submitted=ctx.patch_submitted)
    except BaseException as exc:
        result.update(state='CONTINUATION_STOPPED_NO_RETRY', exception_type=type(exc).__name__)
    finally:
        ctx.stop_agent_session()
        if not manager.closed:
            manager.stop(manager.container.id)
        budget.tools_used = ctx.tool_calls_used
        result.update(budget=budget.snapshot(), physical_provider_requests=provider.transport.physical_requests,
                      total_model_requests=budget.calls_used, container_closed=manager.closed)
        journal = []
        for index, event in enumerate(manager.events[event_start:]):
            row = {key: value for key, value in event.items() if key not in ('stdout', 'stderr')}
            for field in ('stdout', 'stderr'):
                if field in event:
                    filename = f'command-{index:04d}-{field}.bin'
                    write_new(destination/filename, event[field])
                    row[field] = {'file': filename, **file_binding(destination/filename)}
            journal.append(row)
        write_new(destination/'journal.json', encode(journal))
        write_new(destination/'result.json', encode(result))
    return result
