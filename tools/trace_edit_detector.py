"""Offline edit-attempt evidence; successful commands alone do not prove changed bytes."""
import ast
import json
import re
import shlex


def python_programs(command):
    """Extract inline Python without executing it or interpreting shell substitutions."""
    try:
        words = shlex.split(command)
    except ValueError:
        return []
    programs = []
    for index, word in enumerate(words):
        if re.fullmatch(r'(?:.*/)?python(?:3(?:\.\d+)?)?', word):
            if words[index + 1:index + 2] == ['-c'] and index + 2 < len(words):
                programs.append(words[index + 2])
    match = re.search(r"(?:^|\n)\s*python(?:3)?\s+-\s*<<\s*['\"]?(\w+)['\"]?\s*\n", command)
    if match:
        tail = command[match.end():]
        ending = re.search(r'^' + re.escape(match[1]) + r'\s*$', tail, re.M)
        if ending:
            programs.append(tail[:ending.start()])
    return programs


def mutation_kind(name, arguments):
    if name in ('edit_file', 'write_file'):
        return name
    if name != 'run_command' or not isinstance(arguments, dict):
        return None
    command = arguments.get('command', '')
    if not isinstance(command, str):
        return None
    for program in python_programs(command):
        try:
            tree = ast.parse(program)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ('write', 'writelines', 'write_text', 'write_bytes'):
                    return 'python.' + node.func.attr
    if re.search(r'(?:^|[;\n]|&&|\|\|)\s*(?:sed\s+-i\b|apply_patch\b)', command):
        return 'shell.mutator'
    return None


def observation(step):
    value = step.get('observation', {}).get('content', {})
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def detect_edits(trace):
    """Find executed mutators, rejecting errors and ambiguous shared observations.

    This is a trace heuristic: a successful write may be a no-op or target a
    scratch file. Use a patch or per-call source hashes to prove actual edits.
    """
    events = []
    index = 0
    for step in trace.get('steps', []):
        obs = observation(step)
        calls = step.get('tool_calls', [])
        for call in calls:
            index += 1
            kind = mutation_kind(call.get('function_name'), call.get('arguments', {}))
            if not kind:
                continue
            success = (len(calls) == 1 and obs.get('status') in ('ok', 'success')
                       and not obs.get('error_type') and not obs.get('error_code')
                       and not obs.get('error') and obs.get('exit_code', 0) == 0)
            events.append({'call': index, 'kind': kind, 'executed_without_reported_error': success,
                           'error_type': obs.get('error_type'), 'exit_code': obs.get('exit_code')})
    first = next((event['call'] for event in events if event['executed_without_reported_error']), None)
    return {'first_edit_call': first, 'edit_events': events,
            'evidence_level': 'executed_mutator_heuristic_not_source_byte_proof'}
