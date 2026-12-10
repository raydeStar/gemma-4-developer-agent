"""Inspect eligible, already-exposed solver tool evidence; never evaluator tails."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PRIOR = ROOT / 'eval/dev-loop/20261023-1032-independent-pairs'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')


def decode(value):
    for _ in range(4):
        if not isinstance(value, str):
            return value
        try:
            value = json.loads(value)
        except ValueError:
            try:
                value = json.loads('"' + value + '"')
            except ValueError:
                return {'unparsed': value}
    return value


def main():
    eligibility = load(ROOT / 'eval/execution-20261022/training-audit-eligibility.json')
    sources = eligibility['sources']
    for row in sources:
        assert sha(ROOT / row['path']) == row['sha256'], row['path']
    known = {(ROOT / row['path']).resolve() for row in sources}
    assert {p.resolve() for p in (ROOT / 'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json')} <= known
    tasks = sorted({row['task'] for row in load(PRIOR / 'packet-index.private.json')})
    assert set(tasks) <= {row['task'] for row in eligibility['eligible']}
    frozen = load(PRIOR / 'freeze.json')['files']
    assert all(sha(PRIOR / name) == digest for name, digest in frozen.items())
    records = []
    for family in ('v5l', 'v2'):
        for task in tasks:
            for version in ('a', 'b'):
                prefix = 'eval/lora-rft-20261016' if family == 'v5l' else 'eval/lora-rft-20261020-v2gen'
                segment = 'full' if family == 'v5l' else 'evidence'
                group = ROOT / prefix / f'gen-{version}' / segment / 'working/generation/groups' / task
                path = group / 'results' / f'{family}-{version}' / 'traces' / f'trace_{task}.json'
                if not path.exists():
                    records.append({'family': family, 'task': task, 'version': version, 'missing': True})
                    continue
                actions = []
                for step in load(path)['steps']:
                    for call in step.get('tool_calls', []):
                        actions.append({'step': step.get('step_id'), 'tool': call.get('function_name'),
                                        'arguments': call.get('arguments', {}),
                                        'observation': decode(step.get('observation', {}).get('content', {}))})
                events = []
                for i, action in enumerate(actions):
                    if action['tool'] != 'run_skill_script' or action['arguments'].get('skill_name') != 'verify-fix':
                        continue
                    receipt = decode(action['observation'].get('stdout', ''))
                    check_writes = [a for a in actions[:i] if 'check_issue.py' in str(a['arguments']) and
                                    (a['tool'] == 'write_file' or (a['tool'] == 'run_command' and any(t in str(a['arguments']) for t in ('cat ', 'write_text', 'open(', 'tee '))))]
                    events.append({'action_index': i, 'step': action['step'], 'arguments': action['arguments'],
                                   'receipt': receipt, 'raw_observation': action['observation'],
                                   'last_check_write': check_writes[-1] if check_writes else None,
                                   'following_actions': actions[i+1:], 'preceding_action_count': i,
                                   'nominal_calls_remaining_after': max(0, 28 - (i+1))})
                archived = group / 'agents' / f'{family}-{version}'
                bindings = {}
                for rel in ('skills/verify-fix/scripts/diffcheck.py', 'prompts/system.md', 'agent.yaml'):
                    if (archived / rel).exists():
                        bindings[rel] = sha(archived / rel)
                records.append({'family': family, 'task': task, 'version': version,
                                'trace_path': str(path.relative_to(ROOT)), 'trace_sha256': sha(path),
                                'archived_agent_hashes': bindings, 'tool_actions': len(actions), 'events': events})
    summary = {}
    for family in ('v5l', 'v2'):
        rows = [r for r in records if r['family'] == family]
        events = [e for r in rows for e in r.get('events', [])]
        summary[family] = {'traces': len(rows), 'missing': sum(r.get('missing', False) for r in rows),
                           'traces_using_verify_fix': sum(bool(r.get('events')) for r in rows),
                           'verifier_events': len(events),
                           'verdicts': dict(Counter(e['receipt'].get('verdict', 'UNPARSED') for e in events))}
    save('archived-verifier-audit.json', {'utc': datetime.now(timezone.utc).isoformat(),
         'scope': '32 own traces on the same eight already-exposed eligible tasks; no evaluator fields',
         'eligibility_sources': sources, 'historical_freeze_checked': len(frozen), 'summary': summary, 'records': records})
    print(json.dumps(summary, indent=2))
    for row in records:
        for event in row.get('events', []):
            print(row['family'], row['task'], row['version'], event['step'], event['receipt'].get('verdict'),
                  'nominal remaining', event['nominal_calls_remaining_after'],
                  'next', [(a['step'], a['tool']) for a in event['following_actions'][:4]])
    print('Archived evidence inspected. No fresh model has been summoned.')


if __name__ == '__main__':
    main()
