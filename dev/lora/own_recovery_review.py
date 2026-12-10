"""Review retained base-model recovery prefixes without rewriting trace contents."""
import copy
import json

from audit_sft_recovery import as_dict


def action_suffix_for_render(prior, rendered, generation_header):
    """Tool continuations can stay in the same model turn without another role header."""
    if not rendered.startswith(prior):
        raise ValueError('Action render changed preceding context')
    suffix = rendered[len(prior):]
    if suffix.startswith(generation_header):
        suffix = suffix[len(generation_header):]
    if not suffix.startswith('<|tool_call>') or not suffix.endswith('<|tool_response>'):
        raise ValueError('Unexpected standalone action serialization')
    return suffix


def edit_outcome(content):
    """Require an explicit edit outcome; an arbitrary nonempty response is not success."""
    obj = as_dict(content)
    if isinstance(content, str) and 'mandatory input parameters are not present' in content:
        return 'error'
    if obj is None:
        return 'unknown'
    status = str(obj.get('status', '')).lower()
    if obj.get('error') or status in ('error', 'failed', 'failure'):
        return 'error'
    if status in ('ok', 'success'):
        return 'success'
    return 'unknown'


def first_recovery(trace):
    pending, diagnostics = {}, {'edit_errors': 0, 'pathless_edit_errors': 0, 'unknown_edit_outcomes': 0}
    for index, step in enumerate(trace['steps']):
        calls = step.get('tool_calls') or []
        if len(calls) != 1:
            continue
        call = calls[0]
        if call.get('function_name') not in ('edit_file', 'write_file'):
            continue
        observation = step.get('observation') or {}
        outcome = edit_outcome(observation.get('content'))
        args = call.get('arguments')
        path = args.get('filepath') if isinstance(args, dict) else None
        if outcome == 'error':
            diagnostics['edit_errors'] += 1
            if not isinstance(path, str) or not path:
                diagnostics['pathless_edit_errors'] += 1
            else:
                pending.setdefault(path, []).append(index)
        elif outcome == 'unknown':
            diagnostics['unknown_edit_outcomes'] += 1
        elif isinstance(path, str) and path in pending:
            return {'target_step_index': index, 'failure_step_indices': pending[path],
                    'filepath': path, 'target_tool': call['function_name']}, diagnostics
    return None, diagnostics


def exact_trace_prefix(trace, target):
    """Preserve recorded strings and parsed args; exclude the target's observation."""
    stop = target['target_step_index']
    if not target['failure_step_indices'] or not all(0 <= i < stop for i in target['failure_step_indices']):
        raise ValueError('Target must follow its explicit recorded error')
    messages, source_map, ids = [], [], set()
    for index, step in enumerate(trace['steps'][:stop + 1]):
        source = step.get('source')
        event = (step.get('extra') or {}).get('event_type')
        message = step.get('message')
        if not isinstance(message, str):
            raise ValueError('Missing recorded text; do not fabricate an empty message')
        if source in ('system', 'user'):
            expected = 'system_instruction' if source == 'system' else 'task_prompt'
            if event != expected or step.get('observation') or step.get('tool_calls'):
                raise ValueError('Unsupported system event or compaction in selected prefix')
            messages.append({'role': source, 'content': message, 'train': False})
            source_map.append({'message_index': len(messages)-1, 'trace_step_index': index, 'kind': event})
            continue
        calls = step.get('tool_calls') or []
        if source != 'agent' or len(calls) != 1 or event != 'thinking':
            raise ValueError('Unsupported or ambiguous assistant event in selected prefix')
        call = calls[0]
        call_id, name, args = call.get('tool_call_id'), call.get('function_name'), call.get('arguments')
        if not isinstance(call_id, str) or not call_id or call_id in ids:
            raise ValueError('Missing or duplicate trace-assigned call ID')
        if not isinstance(name, str) or not isinstance(args, dict):
            raise ValueError('Missing parsed tool identity/arguments')
        ids.add(call_id)
        messages.append({'role': 'assistant', 'content': '', 'reasoning_content': message,
                         'tool_calls': [{'id': call_id, 'type': 'function',
                             'function': {'name': name, 'arguments': copy.deepcopy(args)}}],
                         'train': index == stop})
        source_map.append({'message_index': len(messages)-1, 'trace_step_index': index, 'kind': 'action'})
        observation = step.get('observation')
        if not isinstance(observation, dict) or not isinstance(observation.get('content'), str):
            raise ValueError('Missing exact tool observation')
        if (observation.get('extra') or {}).get('tool_name') != name:
            raise ValueError('Tool result does not match the recorded call name')
        if index == stop:
            if edit_outcome(observation['content']) != 'success':
                raise ValueError('Target lacks an explicit success observation')
            continue
        messages.append({'role': 'tool', 'tool_call_id': call_id, 'content': observation['content'], 'train': False})
        source_map.append({'message_index': len(messages)-1, 'trace_step_index': index, 'kind': 'observation'})
    if not messages or messages[-1]['role'] != 'assistant' or sum(m['train'] for m in messages) != 1:
        raise ValueError('Target supervision boundary is invalid')
    return messages, source_map
