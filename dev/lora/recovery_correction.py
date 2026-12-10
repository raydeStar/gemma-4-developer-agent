"""One correction at a captured boundary; no teacher API or automatic retry."""
import copy
from dataclasses import asdict
import inspect
import json
import math
from pathlib import Path
import shlex
import tempfile
import time

from recovery_container_capsule import capture_wire_boundary, encode, file_binding, validate_capsule, write_new
from recovery_prepared_runtime import RuntimeStateLost, digest, resolve_path
from render_sft import normalize


def strict_json(body):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('Nonfinite JSON value')
    return json.loads(body, object_pairs_hook=unique, parse_constant=invalid)


def payload_tools(payload):
    result = {}
    for tool in payload.get('tools') or []:
        function = tool.get('function', {})
        name = function.get('name')
        if tool.get('type') != 'function' or not isinstance(name, str) or name in result:
            raise ValueError('Unsupported or duplicate captured tool declaration')
        result[name] = function.get('parameters')
    if not result:
        raise ValueError('Missing captured tool declarations')
    return result


def previous_call_ids(payload):
    ids = []
    for message in payload['messages']:
        for call in message.get('tool_calls') or []:
            ids.append(call.get('id'))
    if any(not isinstance(value, str) or not value for value in ids) or len(set(ids)) != len(ids):
        raise ValueError('Missing or duplicate prior tool call identity')
    return set(ids)


def check_declared_arguments(payload, name, arguments):
    from jsonschema import Draft202012Validator
    declarations = payload_tools(payload)
    if name not in declarations:
        raise ValueError('Teacher action was not declared in the captured request')
    schema = declarations[name]
    def local_only(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ('$ref', '$dynamicRef'):
                    raise ValueError('Schema references need a separately bound resolver')
                local_only(child)
        elif isinstance(value, list):
            for child in value:
                local_only(child)
    local_only(schema)
    if not isinstance(schema, dict):
        raise ValueError('Captured tool needs an explicit parameter schema')
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(arguments)


def one_action(raw_response, *, tools, payload):
    response = strict_json(raw_response)
    choices = response.get('choices')
    if not isinstance(choices, list) or len(choices) != 1 or choices[0].get('index') != 0:
        raise ValueError('Exactly one teacher completion is required')
    choice = choices[0]
    if choice.get('finish_reason') != 'tool_calls':
        raise ValueError('Incomplete or non-action teacher response')
    calls = choice['message'].get('tool_calls')
    if not isinstance(calls, list) or len(calls) != 1:
        raise ValueError('Exactly one teacher tool action is required')
    call = calls[0]
    if (call.get('type') != 'function' or not isinstance(call.get('id'), str)
            or not call['id'] or call['id'] in previous_call_ids(payload)):
        raise ValueError('Missing, reused or unsupported action identity')
    function = call.get('function', {})
    if function.get('name') not in tools or not isinstance(function.get('arguments'), str):
        raise ValueError('Teacher action is outside the bound registry')
    args = strict_json(function['arguments'])
    if not isinstance(args, dict):
        raise ValueError('Tool arguments must be an object')
    signature = inspect.signature(tools[function['name']])
    signature.bind(**args)  # Do not silently discard extra or missing arguments.
    check_declared_arguments(payload, function['name'], args)
    return {'id': call['id'], 'name': function['name'], 'arguments': args,
            'raw_response_sha256': digest(raw_response), 'payload_sha256': digest(encode(payload))}


def corrective_message(action):
    return {'role': 'assistant', 'content': '', 'tool_calls': [{
        'id': action['id'], 'type': 'function', 'function': {
            'name': action['name'], 'arguments': copy.deepcopy(action['arguments'])}}]}


def render_correction(tokenizer, payload, action, *, max_tokens=16384):
    """Keep the complete captured wire prefix and supervise only the new action."""
    messages = payload.get('messages')
    if not isinstance(messages, list) or not messages or messages[-1].get('role') != 'tool':
        raise ValueError('Expected the complete post-tool recovery prefix')
    if action['payload_sha256'] != digest(encode(payload)):
        raise ValueError('Action does not bind this captured request')
    check_declared_arguments(payload, action['name'], action['arguments'])
    kwargs = payload.get('chat_template_kwargs') or {}
    if not isinstance(kwargs, dict) or set(kwargs) - {'enable_thinking'}:
        raise ValueError('Unbound chat template settings')
    tools = payload.get('tools')
    prior_messages = normalize(copy.deepcopy(messages))
    def render(rows):
        return tokenizer.apply_chat_template(rows, tools=tools, tokenize=False,
                                              add_generation_prompt=False, **kwargs)
    prior = render(prior_messages)
    full = render(prior_messages + [corrective_message(action)])
    if not full.startswith(prior):
        raise ValueError('Corrective render changed the preceding context')
    suffix = full[len(prior):]
    if not suffix.startswith('<|tool_call>') or not suffix.endswith('<|tool_response>'):
        raise ValueError('Unexpected native correction serialization')
    encoded = tokenizer(full, add_special_tokens=False, return_offsets_mapping=True)
    ids, offsets = encoded['input_ids'], encoded['offset_mapping']
    if len(ids) > max_tokens:
        raise ValueError('Complete prefix exceeds token cap; no truncation')
    if any(start < len(prior) < end for start, end in offsets):
        raise ValueError('A token crosses the context/action boundary')
    labels = [token if start >= len(prior) and end > start else -100
              for token, (start, end) in zip(ids, offsets)]
    if not any(label != -100 for label in labels[1:]):
        raise ValueError('No supervised correction tokens after shift')
    return {'input_ids': ids, 'labels': labels, 'rendered_text': full,
            'prefix_chars': len(prior), 'prefix_sha256': digest(prior.encode()),
            'action_sha256': digest(encode(action)), 'context_tokens': len(ids),
            'supervised_tokens': sum(label != -100 for label in labels[1:]),
            'future_observation_present': False, 'training_admission': False}


def capture_correction_boundary(ctx, client, destination, *, record, bindings, **limits):
    """Attach original limits at capture, never invent them during restoration."""
    record = copy.deepcopy(record)
    saved = record['budget_at_capture']
    if (saved['model_calls_used'] != ctx.llm_calls_used or saved['tool_calls_used'] != ctx.tool_calls_used
            or ctx.agent_start_time is None or ctx.agent_end_time is not None):
        raise ValueError('Capture no longer agrees with the active context')
    record['episode_time_limit_seconds'] = ctx.budget.time_minutes * 60
    record['continuation_settings'] = {
        'budget': asdict(ctx.budget), 'harness': asdict(ctx.harness)}
    RemainingBudget(record, total_calls=ctx.budget.turns, total_tools=ctx.budget.tool_calls,
                    total_seconds=record['episode_time_limit_seconds'])
    return capture_wire_boundary(ctx.docker, client, destination, record=record, bindings=bindings, **limits)


def load_boundary(directory, *, manifest_sha256):
    """Only accept request, budget and state evidence covered by one manifest."""
    directory = Path(directory)
    manifest = validate_capsule(directory, manifest_sha256)
    required = {'evidence-request.bin', 'evidence-boundary.json', 'evidence-bindings.json'}
    if not required <= set(manifest['files']):
        raise ValueError('Capsule lacks correction evidence')
    payload = strict_json((directory/'evidence-request.bin').read_bytes())
    record = strict_json((directory/'evidence-boundary.json').read_bytes())
    if (record.get('state') != 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE'
            or record.get('wire_capture', {}).get('next_request_sent') is not False
            or record['wire_capture']['request_sha256'] != digest((directory/'evidence-request.bin').read_bytes())):
        raise ValueError('Unbound or already sent recovery request')
    payload_tools(payload)
    previous_call_ids(payload)
    if not record.get('continuation_settings'):
        raise ValueError('Original execution settings were not captured')
    return {'manifest_sha256': manifest_sha256, 'manifest': manifest, 'record': record, 'payload': payload}


class RemainingBudget:
    """Carry the captured allowance; start the active clock only at execution."""
    def __init__(self, record, *, total_calls, total_tools, total_seconds, clock=time.perf_counter):
        saved = record['budget_at_capture']
        integers = (total_calls, total_tools, saved.get('model_calls_used'), saved.get('tool_calls_used'),
                    saved.get('remaining_calls'), saved.get('remaining_tool_calls'))
        if any(type(value) is not int or value < 0 for value in integers):
            raise ValueError('Explicit integer budget provenance required')
        self.calls_used, self.tools_used = saved['model_calls_used'], saved['tool_calls_used']
        if (saved.get('max_model_calls') != total_calls or saved.get('max_tool_calls') != total_tools
                or saved['remaining_calls'] != total_calls - self.calls_used
                or saved['remaining_tool_calls'] != total_tools - self.tools_used):
            raise ValueError('Original call/tool budget changed')
        self.seconds = saved.get('remaining_seconds')
        if (record.get('episode_time_limit_seconds') != total_seconds
                or type(total_seconds) not in (int, float) or not math.isfinite(total_seconds) or total_seconds <= 0
                or type(self.seconds) not in (int, float) or not math.isfinite(self.seconds)
                or not 0 < self.seconds <= total_seconds):
            raise ValueError('Invalid captured time budget')
        physical = record['wire_capture'].get('provider_requests_sent')
        if type(physical) is not int or physical != self.calls_used:
            raise ValueError('Physical and recorded model call counters disagree')
        self.total_calls, self.total_tools, self.total_seconds = total_calls, total_tools, total_seconds
        self.clock, self.started = clock, None

    def start(self):
        if self.started is not None:
            raise ValueError('The episode clock cannot be reset')
        self.started = self.clock()

    @property
    def remaining_seconds(self):
        return max(0.0, self.seconds - (self.clock() - self.started if self.started is not None else 0.0))

    def require(self, *, model=False, tool=False):
        if (self.remaining_seconds <= 0 or model and self.calls_used >= self.total_calls
                or tool and self.tools_used >= self.total_tools):
            raise RuntimeStateLost('Original episode allowance exhausted')

    def snapshot(self):
        return {'max_model_calls': self.total_calls, 'max_tool_calls': self.total_tools,
                'model_calls_used': self.calls_used, 'tool_calls_used': self.tools_used,
                'remaining_calls': self.total_calls-self.calls_used,
                'remaining_tool_calls': self.total_tools-self.tools_used,
                'remaining_seconds': self.remaining_seconds}


def restored_context(runtime, config, task, *, capsule, manifest_sha256, clock=time.perf_counter):
    """Reuse the adapter's tools; never restart a sandbox or recreate a baseline."""
    from swegemma.harness import agent_runner
    manager = runtime.manager
    boundary = load_boundary(capsule, manifest_sha256=manifest_sha256)
    record, manifest = boundary['record'], boundary['manifest']
    if (record['continuation_settings'] != {
            'budget': asdict(config.budget), 'harness': asdict(config.harness)}
            or (manifest['task_id'], manifest['base_commit'], manifest['root']) !=
               (task.instance_id, task.base_commit, manager.root)):
        raise ValueError('Restored task or execution settings changed')
    if config.budget.cost_usd is not None or config.budget.total_tokens is not None:
        raise ValueError('Cost/token limits need captured consumption before continuation')
    if (not manager.started or manager.closed or manager.sealed
            or manager.attestation.get('restored_boundary_manifest_sha256') != manifest_sha256
            or manager.attestation.get('fresh_base_run') is not False):
        raise ValueError('Expected the already restored boundary manager')
    budget = RemainingBudget(record, total_calls=config.budget.turns, total_tools=config.budget.tool_calls,
                             total_seconds=config.budget.time_minutes*60, clock=clock)
    bound = runtime.bind_runner(agent_runner.run_agent_sandbox, config, task)
    for name in runtime.SETUP:
        bound.__globals__[name](manager, manager.container.id)
    cls = bound.__globals__['SwegemmaContext']
    ctx = cls(docker_manager=manager, container_id=manager.container.id,
              problem_statement=task.problem_statement, task=task, repo=task.repo,
              graph_dir=config.graph_dir, embeddings_dir=config.embeddings_dir,
              budget=config.budget, harness=config.harness)
    ctx.llm_calls_used, ctx.tool_calls_used = budget.calls_used, budget.tools_used
    ctx.recovery_boundary = boundary
    return ctx, ctx.create_tools(), budget


def file_witness(manager, filepath):
    """Read exact bytes via the independently bound sandbox transfer path."""
    path = str(resolve_path(filepath, manager.root, allow_root=False))
    origin = manager.origin
    manager.origin = 'correction-verification'
    try:
        exists = manager.exec(manager.container.id, 'test -e ' + shlex.quote(path) + ' || test -L ' + shlex.quote(path), timeout=30)
        if exists.exit_code == 1:
            return None
        if exists.exit_code != 0:
            raise RuntimeStateLost('Cannot establish pre/post file existence')
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory)/'witness'
            manager.copy_from(manager.container.id, path, local)
            return local.read_bytes()
    finally:
        manager.origin = origin


def local_verdict(action, observation, before, after, events, ctx):
    result = {'tool_accepted': isinstance(observation, dict) and observation.get('status') == 'ok',
              'effect_verified': False, 'execution_verified': False, 'final_repair_verified': False}
    if not result['tool_accepted']:
        return {**result, 'reason': 'TOOL_DID_NOT_REPORT_SUCCESS'}
    name, args = action['name'], action['arguments']
    if name == 'write_file':
        result['effect_verified'] = isinstance(args.get('content'), str) and after == args['content'].encode()
        result['reason'] = 'EXACT_WRITTEN_BYTES' if result['effect_verified'] else 'WRITE_STATE_MISMATCH'
    elif name == 'edit_file':
        old, new = args.get('old_string'), args.get('new_string')
        expected = None
        if before is not None and isinstance(old, str) and isinstance(new, str) and old:
            try:
                text = before.decode('utf-8')
                count = text.count(old)
                multiple = args.get('allow_multiple', False)
                multiple = multiple.strip().lower() in ('true', '1', 'yes') if isinstance(multiple, str) else bool(multiple)
                if count == 1 or multiple and count > 0:
                    expected = text.replace(old, new, -1 if multiple else 1).encode()
            except UnicodeDecodeError:
                pass
        result['effect_verified'] = expected is not None and after == expected
        result['reason'] = 'EXACT_LITERAL_EDIT_BYTES' if result['effect_verified'] else 'NONLITERAL_OR_UNVERIFIED_EDIT'
    elif name == 'run_command':
        exact = [event for event in events if event.get('command') == args.get('command')
                 and event.get('state') == 'EXECUTED' and type(event.get('exit_code')) is int]
        result['execution_verified'] = len(exact) == 1 and exact[0]['exit_code'] == 0
        result['reason'] = 'COMMAND_EXECUTED_INTENT_NOT_INFERRED'
    elif name == 'read_file':
        if before is not None and before == after:
            lines = before.decode('utf-8', errors='replace').splitlines()
            start, end = observation.get('start_line'), observation.get('end_line')
            if type(start) is int and type(end) is int:
                text = '\n'.join(lines[max(0,start-1):end])
                limit = ctx.harness.max_file_chars
                if limit is not None:
                    text = text[:limit]
                result['effect_verified'] = text == observation.get('content')
        result['reason'] = 'READ_OBSERVATION_CHECKED_AGAINST_FILE'
    elif name == 'submit_patch':
        result['execution_verified'] = bool(ctx.patch_submitted and
            observation.get('patch_size') == len(ctx.submitted_patch or ''))
        result['reason'] = 'PATCH_CAPTURED_REPAIR_NOT_VERIFIED'
    elif name == 'get_status':
        result['execution_verified'] = observation.get('tool_calls_used') == ctx.tool_calls_used
        result['reason'] = 'BUDGET_OBSERVATION_ONLY'
    return result


async def execute_correction(ctx, tools, budget, action, destination, *, rendered, raw_teacher_response,
                             capsule_manifest_sha256):
    """Execute at most once; retain raw action, pre/post witnesses and negative labels."""
    from google.adk.tools import FunctionTool
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    payload = ctx.recovery_boundary['payload']
    if one_action(raw_teacher_response, tools=tools, payload=payload) != action:
        raise ValueError('Correction differs from the bound teacher response')
    if rendered.get('action_sha256') != digest(encode(action)):
        raise ValueError('Render does not bind this exact correction')
    if digest(raw_teacher_response) != action['raw_response_sha256']:
        raise ValueError('Teacher response bytes changed')
    manager = ctx.docker
    if manager.attestation.get('restored_boundary_manifest_sha256') != capsule_manifest_sha256:
        raise ValueError('Correction state does not match the capsule')
    write_new(destination/'start.json', encode({'action': action, 'capsule_manifest_sha256': capsule_manifest_sha256,
              'budget': budget.snapshot(), 'render_sha256': digest(encode(rendered))}))
    write_new(destination/'teacher-response.bin', raw_teacher_response)
    write_new(destination/'render.json', encode(rendered))
    event_start = len(manager.events)
    before = after = None
    result = None
    try:
        budget.require(tool=action['name'] not in ('get_status', 'submit_patch'))
        budget.start()
        # The resumed context keeps the full budget and its already consumed part.
        ctx.agent_start_time = time.perf_counter() - (budget.total_seconds-budget.seconds)
        filepath = action['arguments'].get('filepath')
        if action['name'] in ('read_file', 'write_file', 'edit_file'):
            before = file_witness(manager, filepath)
            if before is not None:
                write_new(destination/'before.bin', before)
        observation = await FunctionTool(tools[action['name']]).run_async(args=copy.deepcopy(action['arguments']), tool_context=None)
        budget.tools_used = ctx.tool_calls_used
        if action['name'] in ('read_file', 'write_file', 'edit_file'):
            after = file_witness(manager, filepath)
            if after is not None:
                write_new(destination/'after.bin', after)
        write_new(destination/'observation.json', encode(observation))
        budget.require()
        verdict = local_verdict(action, observation, before, after, manager.events[event_start:], ctx)
        result = {'state': 'CORRECTION_EXECUTED', 'action': action, 'observation': observation,
                  'capsule_manifest_sha256': capsule_manifest_sha256,
                  'verification': verdict, 'budget': budget.snapshot(), 'training_admission': False}
    except BaseException as exc:
        budget.tools_used = ctx.tool_calls_used
        result = {'state': 'CORRECTION_FAILED_NO_RETRY', 'exception_type': type(exc).__name__,
                  'reason': str(exc), 'budget': budget.snapshot(), 'training_admission': False}
        ctx.stop_agent_session()
        if not manager.closed:
            manager.stop(manager.container.id)
    try:
        journal = []
        for index, event in enumerate(manager.events[event_start:]):
            row = {key: value for key, value in event.items() if key not in ('stdout', 'stderr')}
            for field in ('stdout', 'stderr'):
                if field in event:
                    name = f'command-{index:04d}-{field}.bin'
                    write_new(destination/name, event[field])
                    row[field] = {'file': name, **file_binding(destination/name)}
            journal.append(row)
        write_new(destination/'journal.json', encode(journal))
        result['artifact_bindings'] = {path.name: file_binding(path) for path in sorted(destination.iterdir())}
        write_new(destination/'result.json', encode(result))
    except BaseException:
        ctx.stop_agent_session()
        if not manager.closed:
            manager.stop(manager.container.id)
        raise
    if result['state'] != 'CORRECTION_EXECUTED' or not result['verification']['tool_accepted']:
        ctx.stop_agent_session()
        if not manager.closed:
            manager.stop(manager.container.id)
    return result


def continuation_payload(original, action, result):
    """Prepare the complete next request; do not send it or change sampling/settings."""
    if result['state'] != 'CORRECTION_EXECUTED' or not result['verification']['tool_accepted']:
        raise ValueError('Failed correction cannot request continuation')
    if result['action'] != action or action['payload_sha256'] != digest(encode(original)):
        raise ValueError('Continuation action, observation or request binding changed')
    payload = copy.deepcopy(original)
    message = corrective_message(action)
    message['tool_calls'][0]['function']['arguments'] = json.dumps(action['arguments'], separators=(',', ':'))
    payload['messages'].extend([message, {'role': 'tool', 'tool_call_id': action['id'],
                                        'content': json.dumps(result['observation'], ensure_ascii=False)}])
    return payload
