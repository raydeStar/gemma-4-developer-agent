"""Keep original solver commands for manual review, including native CLI checks."""
from prepare_audit import OUT, ROOT, load, save, sha


def main():
    records = []
    for row in load(OUT / 'original-checks.json')['records']:
        source = ROOT / row['source']
        assert sha(source) == row['sha256']
        events = []
        for step in load(source).get('steps', []):
            for call in step.get('tool_calls', []):
                name = call.get('function_name')
                args = call.get('arguments', {})
                if name != 'run_command' and not (name == 'run_skill_script' and 'verify' in str(args)):
                    continue
                observation = step.get('observation', {}).get('content', {})
                events.append({'step_id': step.get('step_id'), 'tool': name,
                               'arguments': args, 'own_tool_observation': observation})
        records.append({**{k: row[k] for k in ('task', 'version', 'source', 'sha256')}, 'events': events})
    save(OUT / 'original-commands.json', {
        'scope': 'All own shell commands and verification skills; evaluator fields never read',
        'reason': 'The initial lexical extractor omitted native CLI checks. This is evidence auditing, not a test-selector change.',
        'records': records})
    print('Original command evidence preserved. Even the quiet CLI gets its day in court.')


if __name__ == '__main__':
    main()
