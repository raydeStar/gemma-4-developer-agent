"""Verify saved attempt bytes before admitting on-policy training trajectories.

These checks establish consistency of local artifacts, not independent proof that
an untrusted collector ran the declared model. Live collector fidelity remains a
separate prerequisite. No model, sandbox, or network call happens here.
"""
import hashlib
import json
from pathlib import Path


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def checked_file(root, record):
    root = Path(root).resolve()
    relative = Path(record['path'])
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Artifact path escapes evidence or is missing')
    body = path.read_bytes()
    if digest(body) != record['sha256']:
        raise ValueError('Artifact bytes differ from receipt')
    return path, body


def verify_attempt(root, attempt):
    """Return exact per-request examples only after all successful-attempt checks."""
    _, patch = checked_file(root, {'path': attempt['agent_patch_path'], 'sha256': attempt['agent_patch_sha256']})
    verification = attempt['final_verification']
    _, raw = checked_file(root, verification)
    result = json.loads(raw)
    tests = [c for c in result.get('commands', []) if ' -m pytest ' in c.get('command', '')]
    if (result.get('resolved') is not True or result.get('test_exit_code') != 0 or result.get('error_message')
            or len(tests) != 1 or tests[0].get('tests', 0) <= tests[0].get('skipped', 0) or tests[0].get('errors', 0) != 0
            or tests[0].get('failures', 0) != 0 or verification['tests'] != tests[0]['tests']
            or verification['agent_patch_sha256'] != digest(patch)):
        raise ValueError('Saved final verifier does not support claimed clean pass')
    capture_path, raw = checked_file(root, attempt['wire_capture'])
    capture = json.loads(raw)
    if (capture.get('state') != 'COMPLETE' or capture.get('identity') != attempt['identity']
            or capture.get('task') != attempt['task'] or capture.get('attempt') != attempt['attempt']):
        raise ValueError('Capture is incomplete or differs from attempt identity')
    tools_path, tools_raw = checked_file(root, capture['tools'])
    tools = json.loads(tools_raw)
    if digest(tools_raw) != attempt['identity']['tools_sha256'] or not isinstance(tools, list) or not tools:
        raise ValueError('Frozen deploy tools are missing or changed')
    calls = capture.get('calls', [])
    if not calls or [c['index'] for c in calls] != list(range(1, len(calls) + 1)):
        raise ValueError('Capture call sequence is missing or discontinuous')
    manifest_dirs, examples, saw_tools = set(), [], False
    for call in calls:
        request_path, request_raw = checked_file(root, call['request'])
        response_path, response_raw = checked_file(root, call['response'])
        receipt_path, receipt_raw = checked_file(root, call['receipt'])
        if not (request_path.parent == response_path.parent == receipt_path.parent):
            raise ValueError('Request and response are not from the same captured call')
        if request_path.parent in manifest_dirs:
            raise ValueError('Duplicate captured call directory')
        manifest_dirs.add(request_path.parent)
        receipt, request, response = map(json.loads, (receipt_raw, request_raw, response_raw))
        if (receipt.get('state') != 'PROVIDER_RESPONSE_CAPTURED' or receipt.get('http_status') != 200
                or receipt.get('request_sha256') != digest(request_raw)
                or receipt.get('response_sha256') != digest(response_raw)
                or receipt.get('index') != call['index']):
            raise ValueError('Wire receipt is incomplete or does not bind captured bytes')
        model = attempt['identity']['model']
        if request.get('model') != model or response.get('model') != model:
            raise ValueError('Captured model differs from the frozen learner')
        request_tools = request.get('tools') or []
        if request_tools:
            if canonical(request_tools) != canonical(tools):
                raise ValueError('Captured deploy tool schemas changed')
            saw_tools = True
        if request.get('stream', False) is not False or request.get('n', 1) != 1:
            raise ValueError('Expected nonstream single-choice request')
        choices = response.get('choices')
        if not isinstance(choices, list) or len(choices) != 1 or choices[0].get('index') != 0:
            raise ValueError('Ambiguous provider completion')
        assistant = choices[0].get('message', {})
        messages = request.get('messages')
        if assistant.get('role') != 'assistant' or not isinstance(messages, list) or not messages:
            raise ValueError('Missing exact request context or assistant response')
        prompt_ids, output_ids = response.get('prompt_token_ids'), choices[0].get('token_ids')
        if any(not isinstance(ids, list) or not ids or any(type(t) is not int or t < 0 for t in ids)
               for ids in (prompt_ids, output_ids)):
            raise ValueError('Exact provider token arrays required')
        usage = response.get('usage', {})
        if usage.get('prompt_tokens') != len(prompt_ids) or usage.get('completion_tokens') != len(output_ids):
            raise ValueError('Provider token accounting differs from captured arrays')
        examples.append({'task': attempt['task'], 'run': str(attempt['attempt']), 'call_index': call['index'],
                         'messages': [dict(m, train=False) for m in messages] + [dict(assistant, train=True)],
                         'request_tools': request_tools, 'prompt_token_ids': prompt_ids,
                         'completion_token_ids': output_ids, 'request_sha256': digest(request_raw),
                         'response_sha256': digest(response_raw), 'thought_loss': True})
    observed_dirs = {p for p in capture_path.parent.iterdir() if p.is_dir() and p.name.isdecimal()}
    if observed_dirs != manifest_dirs or not saw_tools:
        raise ValueError('Capture manifest omits calls or never used the frozen tools')
    return examples
