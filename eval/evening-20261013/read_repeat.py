"""Read the predeclared repeatguard screen without growing its denominator."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from read_paired import BASE, metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    tools = json.loads(args.tools.read_text())
    expected = plan['config']['tasks']
    arms = [BASE.read_arm([args.evidence], bundle, expected, tools) for bundle in plan['config']['bundles']]
    left, right = [{row['task']: row for row in arm['rows']} for arm in arms]
    completed = [task for task in expected if all(task in arm and arm[task]['outcome'] not in ('INCOMPLETE', 'ERROR') for arm in (left, right))]
    baseline, candidate = metrics([left[task] for task in completed]), metrics([right[task] for task in completed])
    outcomes = Counter('wins' if right[task]['resolved'] and not left[task]['resolved'] else
                       'losses' if left[task]['resolved'] and not right[task]['resolved'] else 'ties' for task in completed)
    full = len(completed) == len(expected)
    trace_complete = all(arm['trace_coverage'] == len(expected) for arm in (baseline, candidate))
    advance = (full and trace_complete and candidate['schema_invalid_calls'] == 0 and
               candidate['resolved'] >= baseline['resolved'] and
               candidate['identical_repeated_calls'] < baseline['identical_repeated_calls'])
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'scheduled_pairs': len(expected),
              'completed_pairs': len(completed), 'distinct_repositories': len({t.rsplit('_', 1)[0] for t in expected}),
              'wins': outcomes['wins'], 'losses': outcomes['losses'], 'ties': outcomes['ties'],
              'baseline': baseline, 'repeatguard': candidate,
              'decision': 'KEEP_FOR_FURTHER_TESTING' if advance else 'INCOMPLETE' if not full else 'DO_NOT_ADVANCE',
              'normal_upload_qualified': False, 'promotion': False,
              'limitations': ['Exposed development panel; no exact repeat or disjoint validation.',
                              'Exact repeated calls include valid diagnostics after source changes.',
                              'A prompt rule is not an enforced tool filter.'],
              'arms': arms}
    with args.output.open('x') as out: json.dump(report, out, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key != 'arms'}))


if __name__ == '__main__':
    main()
