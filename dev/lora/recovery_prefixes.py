"""Construct review-only, complete-prefix targets for observed edit recovery."""
import copy

from audit_sft_recovery import events, edit_ok


def recovery_targets(example):
    """Find the first reported same-path success after one or more explicit edit errors."""
    messages = example['messages']
    event_rows, ambiguous = events(messages)
    if ambiguous:
        raise ValueError('multi-call steps require their own reviewed matching policy')
    indices = [i for i, m in enumerate(messages) if m.get('role') == 'assistant' and m.get('tool_calls')]
    if len(indices) != len(event_rows):
        raise ValueError('event-to-message alignment is not unique')
    pending, results = {}, []
    for event, index in zip(event_rows, indices):
        path = (event['arguments'] or {}).get('filepath')
        if event['name'] not in ('edit_file', 'write_file') or not path:
            continue
        if (event['observation'] or {}).get('status') == 'error':
            pending.setdefault(path, []).append(index)
        elif edit_ok(event) and path in pending:
            errors = pending.pop(path)
            if not event['train_flag_enabled']:
                # A successful-looking action excluded upstream remains excluded. No convenient resurrection.
                continue
            reads = [j for prior, j in zip(event_rows, indices)
                     if errors[0] < j < index and prior['name'] == 'read_file'
                     and (prior['arguments'] or {}).get('filepath') == path
                     and prior['observation'] is not None]
            results.append({'target_message_index': index, 'failure_message_indices': errors,
                            'same_path_read_indices_after_first_failure': reads,
                            'target_tool': event['name'], 'filepath': path,
                            'outcome_scope': 'reported_tool_success_not_executed_repair_verification'})
    return results


def complete_prefix(example, target):
    """Retain every preceding message; supervise only the final corrective action."""
    index = target['target_message_index']
    source = example['messages']
    if not (0 <= index < len(source)) or source[index].get('role') != 'assistant':
        raise ValueError('target must be an existing assistant action')
    if not source[index].get('tool_calls') or source[index].get('train') is False:
        raise ValueError('target is not an eligible original action')
    if not all(0 <= i < index for i in target['failure_message_indices']):
        raise ValueError('recovery must follow its failures')
    messages = copy.deepcopy(source[:index + 1])
    for i, message in enumerate(messages):
        message['train'] = i == index
    return {k: copy.deepcopy(v) for k, v in example.items() if k != 'messages'} | {'messages': messages}
