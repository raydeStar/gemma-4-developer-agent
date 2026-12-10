"""Deterministic responder: edits only from exact source visible in its request.

This is a source-availability contract test, emphatically not a model benchmark.
"""
import hashlib
import json
import re

BLOCK = re.compile(r'\[BEGIN_OBSERVED_SOURCE_([0-9a-f]{32})\]\n(.*?)\n\[END_OBSERVED_SOURCE_\1\]', re.S)


def source_blocks(request):
    result = []
    for message in request.get('messages', []):
        text = message.get('content')
        if not isinstance(text, str):
            continue
        for match in BLOCK.finditer(text):
            payload = json.loads(match[2])
            assert len(match[0]) <= 8000
            result.append((match[0], payload))
    return result


def available_source(request):
    result = {}
    for _, payload in source_blocks(request):
        for entry in payload['entries']:
            assert hashlib.sha256(entry['text'].encode()).hexdigest() == entry['sha256']
            result[entry['path']] = entry['text']
    for message in request.get('messages', []):
        if message.get('role') != 'tool':
            continue
        try:
            observation = json.loads(message.get('content', ''))
        except (ValueError, TypeError):
            continue
        if observation.get('status') == 'ok' and 'content' in observation and observation.get('is_truncated') is False:
            result[observation.get('filepath')] = observation['content']
    return result


def repair_command(request):
    observed = available_source(request)
    if not all(path in observed for path in ('packets.py', 'channels.py')):
        return None
    replacements = []
    for path in ('packets.py', 'channels.py'):
        source = observed[path]
        lines = source.splitlines(True)
        expected = 3 if path == 'packets.py' else 2
        assert sum(line.strip() == 'with advisory_scope():' for line in lines) == expected
        updated = ''.join(line[4:] if line.startswith('        ') else line
                          for line in lines if line.strip() != 'with advisory_scope():')
        replacements.append([path, source, updated])
    # Both edits use the request's observed strings, including the docstring.
    return "python3 - <<'PY'\nimport json\nfrom pathlib import Path\nreplacements = json.loads(" + repr(json.dumps(replacements)) + ")\nfor name, old, new in replacements:\n    path = Path(name)\n    current = path.read_text()\n    assert current.count(old) == 1, name\n    path.write_text(current.replace(old, new, 1))\nprint('Exact observations served; no source conjured from thin air.')\nPY"
