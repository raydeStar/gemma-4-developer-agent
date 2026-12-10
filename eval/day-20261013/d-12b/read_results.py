"""Offline task/trace counters; no task prompts, patches or test bodies are emitted."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from jsonschema import Draft7Validator

HERE = Path(__file__).resolve().parent
DAY = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trace_counts(trace, tools):
    validators = {t['function']['name']: Draft7Validator(t['function'].get('parameters', {})) for t in tools}
    seen, reasons = set(), Counter()
    calls = repeated = invalid = 0
    for step in trace.get('steps', []):
        for call in step.get('tool_calls') or []:
            calls += 1
            name, args = call.get('function_name'), call.get('arguments')
            key = (name, json.dumps(args, sort_keys=True, separators=(',', ':')))
            repeated += key in seen
            seen.add(key)
            if name not in validators:
                invalid += 1; reasons['unknown_tool'] += 1
            elif not isinstance(args, dict) or not validators[name].is_valid(args):
                invalid += 1; reasons['argument_schema'] += 1
    return {'trace_calls': calls, 'identical_repeated_calls': repeated,
            'schema_invalid_calls': invalid, 'invalid_reasons': dict(reasons)}


def read_arm(roots, bundle, expected, tools):
    rows, provenance = {}, {}
    # Later explicit segment replaces only its scheduled rows; originals remain on disk.
    for root in roots:
        # The parent retains an empty runs list until grouped workers finish.
        # A cutoff can therefore leave genuine returned rows only in group summaries.
        paths = ([root / 'summary.json'] if (root / 'summary.json').exists() else []) + sorted(root.glob('groups/*/summary.json'))
        if not paths:
            raise ValueError('No result summaries recovered')
        segment = {}
        compared = ('resolved', 'exception', 'skipped', 'error_message', 'wall_seconds', 'total_llm_calls')
        for path in paths:
            data = json.loads(path.read_text())
            provenance[str(path)] = sha(path)
            for row in data['runs']:
                if row['bundle'] != bundle:
                    continue
                task = row['task']
                if task in segment and any(segment[task].get(key) != row.get(key) for key in compared):
                    raise ValueError('Conflicting same-segment result summaries')
                segment[task] = row
        for row in segment.values():
            if row['bundle'] != bundle: continue
            task = row['task']
            if task not in expected: raise ValueError('Unexpected result task')
            error = row.get('error_message') or row.get('exception') or ''
            state = ('INCOMPLETE' if row.get('skipped') else 'ERROR' if row.get('exception') else
                     'FAIL_TIMEOUT' if 'timeout' in error.lower() else
                     'PASS' if row.get('resolved') is True and not error else 'FAIL')
            result = {'task': task, 'outcome': state, 'resolved': state == 'PASS',
                      'timeout': state == 'FAIL_TIMEOUT', 'error_message': error or None,
                      'wall_seconds': row.get('wall_seconds'), 'llm_calls': row.get('total_llm_calls'),
                      'trace_counters': None}
            traces = list(root.glob(f'groups/*/results/{bundle}/traces/trace_{task}.json'))
            if len(traces) > 1: raise ValueError('Ambiguous trace provenance')
            if traces:
                trace = traces[0]
                result['trace_counters'] = trace_counts(json.loads(trace.read_text()), tools)
                result['trace_sha256'] = sha(trace)
            rows[task] = result
    missing = sorted(set(expected) - rows.keys())
    outcomes = Counter(row['outcome'] for row in rows.values())
    traced = [r['trace_counters'] for r in rows.values() if r['trace_counters'] is not None]
    return {'bundle': bundle, 'scheduled': len(expected), 'returned': len(rows), 'missing': missing,
            'resolved': outcomes['PASS'], 'timeouts': outcomes['FAIL_TIMEOUT'], 'outcomes': dict(outcomes),
            'trace_coverage': len(traced), 'trace_calls': sum(t['trace_calls'] for t in traced),
            'schema_invalid_calls': sum(t['schema_invalid_calls'] for t in traced),
            'identical_repeated_calls': sum(t['identical_repeated_calls'] for t in traced),
            'rows': list(rows.values()), 'source_hashes': provenance}


def main():
    plan = json.loads((HERE / 'plan.json').read_text())
    tools = json.loads((HERE / 'tools.json').read_text())
    expected = plan['config']['tasks']
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'task_count': len(expected),
              'definitions': {'repeated': 'Every exact tool-name/argument duplicate after the first within a task, including legitimate repeated diagnostics.',
                              'invalid': 'Unknown tool or arguments rejected by the exact exported schema. Not every runtime tool failure is an invalid call; trace-missing/protocol-only events are not silently counted as zero.'},
              'limitations': plan['limitations']}
    report['control_31b'] = read_arm([DAY / 'colab-attempt2-return-v12', DAY / 'colab-completion-evidence-v13'],
                                    'v4-editguard', expected, tools)
    if len(sys.argv) > 1:
        report['candidate_12b'] = read_arm([Path(sys.argv[1])], plan['config']['bundles'][0], expected, tools)
        control = {r['task']: r for r in report['control_31b']['rows']}
        candidate = {r['task']: r for r in report['candidate_12b']['rows']}
        counts = Counter()
        for task in expected:
            if task not in candidate or candidate[task]['outcome'] in ('INCOMPLETE', 'ERROR'):
                counts['incomplete_or_error'] += 1
            elif candidate[task]['resolved'] and not control[task]['resolved']: counts['wins'] += 1
            elif control[task]['resolved'] and not candidate[task]['resolved']: counts['losses'] += 1
            else: counts['ties'] += 1
        report['paired'] = dict(counts)
        completed = [task for task in expected if task in candidate and candidate[task]['outcome'] not in ('INCOMPLETE', 'ERROR')]
        report['paired']['completed_pairs'] = len(completed)
        report['paired']['control_resolved_on_completed_pairs'] = sum(control[task]['resolved'] for task in completed)
        report['paired']['candidate_resolved_on_completed_pairs'] = sum(candidate[task]['resolved'] for task in completed)
        report['paired']['control_timeouts_on_completed_pairs'] = sum(control[task]['timeout'] for task in completed)
        report['paired']['candidate_timeouts_on_completed_pairs'] = sum(candidate[task]['timeout'] for task in completed)
    name = 'readout-' + datetime.now(timezone.utc).strftime('%H%M%S') + '.json'
    (HERE / name).write_text(json.dumps(report, indent=2))
    print(json.dumps({'receipt': name, **{k: {f: v for f, v in a.items() if f not in ('rows', 'source_hashes')}
                                         for k, a in report.items() if k in ('control_31b', 'candidate_12b', 'paired')}}))


if __name__ == '__main__': main()
