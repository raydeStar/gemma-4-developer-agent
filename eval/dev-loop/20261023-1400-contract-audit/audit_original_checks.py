"""Extract only the solver's own verification actions, never evaluator tails."""
import json
import re
from prepare_audit import OUT, ROOT, load, save, sha


def main():
    tasks = set(load(OUT / 'plan.json')['tasks'])
    earlier = load(ROOT / 'research/r16-20261023/headroom-audit-v2.json')
    records = []
    for row in earlier['rows']:
        if row['task'] not in tasks:
            continue
        path = ROOT / row['trace_path']
        assert sha(path) == row['trace_sha256'], row['trace_path']
        trace = load(path)
        events = []
        for step in trace.get('steps', []):
            for call in step.get('tool_calls', []):
                name = call.get('function_name')
                args = call.get('arguments', {})
                if not isinstance(args, dict):
                    continue
                command = args.get('command', '') if name == 'run_command' else ''
                if not isinstance(command, str):
                    continue
                check = bool(re.search(r'\b(pytest|unittest)\b|python(?:3)?\s+(?:-c|-\s*<<|[^\s]*(?:repro|check|test))', command))
                if name == 'run_skill_script' and 'verify' in str(args):
                    check = True
                if not check:
                    continue
                observation = step.get('observation', {}).get('content', {})
                if isinstance(observation, str):
                    try:
                        observation = json.loads(observation)
                    except ValueError:
                        observation = {'text': observation}
                events.append({'step_id': step.get('step_id'), 'tool': name, 'arguments': args,
                               'own_tool_observation': observation})
        records.append({'task': row['task'], 'version': row['arm'], 'source': row['trace_path'],
                        'sha256': row['trace_sha256'], 'events': events})
    assert len(records) == 16
    save(OUT / 'original-checks.json', {'scope': 'Own run_command and verification-skill actions only; lexical extraction followed by manual review',
                                     'records': records})
    for row in records:
        print(row['task'], row['version'], 'candidate verification actions:', len(row['events']))
    print('Sixteen original traces inspected. Passing words are not passing assertions.')


if __name__ == '__main__':
    main()
