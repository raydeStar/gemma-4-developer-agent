"""Isolated prepared-environment collection hook, separately versioned from v1.

No installed module globals are patched. A function-local namespace supplies
the collection App/context factories and disables the harness retry plugin.
Transport SDK retries, raw generation capture and sandbox quiescence must be
bound by the caller before a real collection run is admitted.
"""
import hashlib
import copy
import inspect
import math
from pathlib import Path
from types import FunctionType

from recovery_boundary import BoundaryStopped, RecoveryBoundaryPlugin


def isolated_function(function, replacements):
    namespace = dict(function.__globals__)
    namespace.update(replacements)
    cloned = FunctionType(function.__code__, namespace, function.__name__,
                          function.__defaults__, function.__closure__)
    cloned.__kwdefaults__ = dict(function.__kwdefaults__ or {})
    return cloned


async def collect_agent(docker, config, task, snapshot_path, *, on_boundary,
                        expected_runner_sha256, base_snapshot_path=None, patch_path=None,
                        provider=None, prepared_runtime=None):
    """Run one caller-admitted task with a boundary stop and normal sandbox cleanup.

This is an integration primitive, not a launch/admission CLI. The caller must
check the roster before decoding a task and bind provider and environment
limits. `on_boundary(context, record)` must save evidence or raise on failure.
"""
    from swegemma.harness import agent_runner
    from recovery_prepared_runtime import RuntimeStateLost
    original = agent_runner.run_agent_sandbox
    source = Path(inspect.getsourcefile(original))
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected_runner_sha256:
        raise ValueError('Installed runner changed; re-admit the integration')
    if prepared_runtime is None or prepared_runtime.manager is not docker:
        raise ValueError('An explicitly bound prepared runtime is required')
    if base_snapshot_path is not None or patch_path is not None:
        raise ValueError('Prepared runtime may not extract or overlay another snapshot')
    original = prepared_runtime.bind_runner(original, config, task)
    if config.concurrency != 1:
        raise ValueError('Collection integration requires one sequential task')
    if (type(config.budget.turns) is not int or config.budget.turns < 1
            or type(config.budget.tool_calls) is not int or config.budget.tool_calls < 1
            or not isinstance(config.budget.time_minutes,(int,float))
            or not math.isfinite(config.budget.time_minutes) or config.budget.time_minutes <= 0):
        raise ValueError('Explicit model, tool and active-time budgets are required')
    box = {}
    original_context = original.__globals__['SwegemmaContext']
    original_app = original.__globals__['App']
    original_trace = original.__globals__['SessionTrace']
    original_retry = original.__globals__['ModelRetryPlugin']
    original_compile = original.__globals__['compile_submission']

    def context_factory(**kwargs):
        if 'context' in box:
            raise RuntimeError('Unexpected second context')
        box['context'] = original_context(**kwargs)
        return box['context']

    def trace_factory():
        box['trace'] = original_trace()
        return box['trace']

    def remaining():
        ctx = box['context']
        return {'remaining_calls': max(0,config.budget.turns-ctx.llm_calls_used),
                'remaining_tool_calls': max(0,config.budget.tool_calls-ctx.tool_calls_used),
                'remaining_seconds': ctx.remaining_time_seconds,
                'model_calls_used': ctx.llm_calls_used, 'tool_calls_used': ctx.tool_calls_used,
                'max_model_calls': config.budget.turns, 'max_tool_calls': config.budget.tool_calls}

    async def save(record):
        box['boundary_record'] = record
        if remaining()['remaining_tool_calls'] < 1:
            record['state'] = 'REJECTED_TOOL_BUDGET_EXHAUSTED'
            raise ValueError('No tool budget remains for a correction')
        if provider and record['state'] == 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE':
            provider.transport.arm(record)
            return
        receipt = await on_boundary(box['context'], record)
        if not isinstance(receipt, dict):
            raise ValueError('Boundary saver must return a structured receipt')
        box['capture_receipt'] = receipt

    async def save_wire(evidence):
        record = copy.deepcopy(evidence['record'])
        record['wire_capture'] = {key:value for key,value in evidence.items()
                                  if key not in ('record','request_body')}
        record['wire_capture']['request_sha256'] = hashlib.sha256(evidence['request_body']).hexdigest()
        record['wire_capture']['provider_requests_sent'] = provider.transport.upstream_requests
        record['wire_capture']['harness_model_calls_at_capture'] = box['context'].llm_calls_used
        record['wire_capture']['next_request_sent'] = False
        box['boundary_record'] = record
        receipt = await on_boundary(box['context'],record)
        if not isinstance(receipt,dict):
            raise ValueError('Boundary saver must return a structured receipt')
        box['capture_receipt'] = receipt
        return receipt

    def compile_factory(**kwargs):
        agent = original_compile(**kwargs)
        return provider.bind_agent(agent) if provider else agent

    if provider:
        provider.bind_capture(save_wire)

    def app_factory(**kwargs):
        if 'plugin' in box or 'context' not in box:
            raise RuntimeError('Unexpected App/context lifecycle')
        plugin = RecoveryBoundaryPlugin(budget=remaining,save_boundary=save,
                                        defer_to_transport=provider is not None)
        box['plugin'] = plugin
        kwargs['plugins'] = [plugin,*kwargs['plugins']]
        return original_app(**kwargs)

    def no_retry_factory():
        plugin = original_retry(max_retries=0)
        box['harness_model_retries'] = plugin.max_retries
        return plugin

    runner = isolated_function(original, {'App':app_factory,'SwegemmaContext':context_factory,
                                'SessionTrace':trace_factory,'ModelRetryPlugin':no_retry_factory,
                                'compile_submission':compile_factory})
    try:
        patch, error, trace = await runner(docker,config,task,snapshot_path,
                                base_snapshot_path=base_snapshot_path,patch_path=patch_path,
                                task_index=1,total_tasks=1,context=None,dashboard=None)
        result = {'state':'BASE_RUN_ENDED_WITHOUT_CAPTURE','agent_patch':patch,'agent_error':error}
    except BoundaryStopped as stopped:
        result = {'state':'BOUNDARY_STOPPED','stop_reason':str(stopped)}
    except RuntimeStateLost as stopped:
        result = {'state':'RUNTIME_STATE_LOST','stop_reason':str(stopped)}
    ctx = box.get('context')
    result.update({'runner_sha256':expected_runner_sha256,
                   'harness_model_retries':box.get('harness_model_retries'),
                   'model_calls_used':ctx.llm_calls_used if ctx else None,
                   'tool_calls_used':ctx.tool_calls_used if ctx else None,
                   'agent_clock_stopped':bool(ctx and ctx.agent_end_time is not None),
                   'boundary_record':box.get('boundary_record'),
                   'capture_receipt':box.get('capture_receipt'),
                   'trace':box.get('trace'),
                   'provider_sdk_retry_policy_verified':bool(provider and provider.bound and provider.client.max_retries == 0),
                   'provider_requests_sent':provider.transport.upstream_requests if provider else None,
                   'serialized_requests':len(provider.transport.attempts) if provider else None,
                   'provider_reported_token_capture_completed':bool(provider and provider.transport.last_response),
                   'raw_generation_capture_verified':False,
                   'prepared_setup_steps':list(prepared_runtime.setup_steps),
                   'prepared_environment':docker.attestation,
                   'execution_events':list(docker.events),
                   'whole_runtime_restore_verified':False,
                   'training_admission':False})
    return result
