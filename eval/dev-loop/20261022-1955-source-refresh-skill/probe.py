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
            result[(entry['path'], entry['start_line'], entry['end_line'])] = entry
    for message in request.get('messages', []):
        if message.get('role') != 'tool':
            continue
        try:
            observation = json.loads(message.get('content', ''))
        except (ValueError, TypeError):
            continue
        if observation.get('status') == 'ok' and observation.get('exit_code') == 0 and isinstance(observation.get('stdout'), str):
            try:
                refreshed = json.loads(observation['stdout'])
            except ValueError:
                refreshed = {}
            if refreshed.get('schema') == 'source-refresh-v1':
                for entry in refreshed.get('entries', []):
                    if entry.get('status') == 'ok':
                        assert hashlib.sha256(entry['text'].encode('utf-8')).hexdigest() == entry['sha256']
                        result[(entry['path'], entry['start_line'], entry['end_line'])] = entry
        if observation.get('status') == 'ok' and 'content' in observation and observation.get('is_truncated') is False:
            if 'start_line' not in observation or 'end_line' not in observation:
                continue
            entry = {'path': observation['filepath'], 'start_line': observation['start_line'],
                     'end_line': observation['end_line'], 'total_lines': observation.get('total_lines'),
                     'text': observation['content']}
            result[(entry['path'], entry['start_line'], entry['end_line'])] = entry
    return result


def repair_command(request):
    observed = available_source(request)
    if not all(any(key[0] == path for key in observed) for path in ('packets.py', 'channels.py')):
        return None
    replacements = []
    for path in ('packets.py', 'channels.py'):
        entries = sorted((entry for key, entry in observed.items() if key[0] == path), key=lambda e: e['start_line'])
        expected = 3 if path == 'packets.py' else 2
        assert sum(line.strip() == 'with advisory_scope():' for entry in entries for line in entry['text'].splitlines()) == expected
        for left, right in zip(entries, entries[1:]):
            assert left['end_line'] < right['start_line'], 'Overlapping observations are not a fabricated whole file'
        for entry in entries:
            source = entry['text']
            lines = source.splitlines(True)
            updated = ''.join(line[4:] if line.startswith('        ') else line
                              for line in lines if line.strip() != 'with advisory_scope():')
            replacements.append([path, source, updated])
    # Both edits use the request's observed strings, including the docstring.
    return "python3 - <<'PY'\nimport json\nfrom pathlib import Path\nreplacements = json.loads(" + repr(json.dumps(replacements)) + ")\nfor name, old, new in replacements:\n    path = Path(name)\n    current = path.read_text()\n    assert current.count(old) == 1, name\n    path.write_text(current.replace(old, new, 1))\nprint('Exact observations served; no source conjured from thin air.')\nPY"
