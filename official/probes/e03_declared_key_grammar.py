"""E03g candidate: declare top-level keys while leaving nested data alone."""

import re


def declared_key_grammar(grammar, request):
    if 'e03g-' in grammar:
        raise ValueError('Candidate rule collision or double application')
    lines = grammar.splitlines()
    extra = []
    seen = set()
    replacements = {}
    for tool in request['tools']:
        function = tool['function']
        name = function['name']
        if not re.fullmatch(r'[a-z][a-z0-9_]*', name):
            raise ValueError('Unqualified tool name')
        rule = 'tool-' + name.replace('_', '-')
        if rule in seen:
            raise ValueError('Duplicate or colliding tool rule')
        seen.add(rule)
        params = function['parameters']
        if params.get('type', '').lower() != 'object' or 'additionalProperties' in params:
            raise ValueError('Unqualified top-level object schema')
        properties = params.get('properties')
        if not isinstance(properties, dict) or any(not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key) for key in properties):
            raise ValueError('Unqualified property names')
        original = f'{rule} ::= ("{name}") gemma4-dict'
        if lines.count(original) != 1:
            raise ValueError('Unexpected pinned tool-rule shape')
        prefix = 'e03g-' + rule
        replacements[original] = f'{rule} ::= ("{name}") {prefix}-dict'
        if not properties:
            extra.append(f'{prefix}-dict ::= "{{" space "}}"')
        else:
            alternatives = ' | '.join('"' + key + '"' for key in properties)
            extra.extend((f'{prefix}-key ::= {alternatives}',
                f'{prefix}-kv ::= {prefix}-key ":" space gemma4-value',
                f'{prefix}-dict ::= "{{" space ("}}" | {prefix}-kv ("," space {prefix}-kv)* space "}}")'))
    existing_tool_rules = {line.split(' ::= ', 1)[0] for line in lines if line.startswith('tool-') and not line.startswith('tool-call ')}
    if existing_tool_rules != seen:
        raise ValueError('Unmapped or missing tool rules')
    # The generic dictionary is deliberately untouched: its keys may be paths,
    # labels or other data, not a butler's approved parameter-name stationery.
    return '\n'.join(replacements.get(line, line) for line in lines) + '\n' + '\n'.join(extra) + '\n'
