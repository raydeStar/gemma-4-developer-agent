"""Same-task, segmented exact-engine readout; the denominator keeps its shoes on."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import importlib.util
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
DAY = HERE.parent / 'day-20261013'
SPEC = importlib.util.spec_from_file_location('day_reader', DAY / 'd-12b/read_results.py')
BASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE)


def combine_missing_segments(segments):
    rows = {}
    for segment in segments:
        for row in segment['rows']:
            if row['task'] in rows and rows[row['task']]['outcome'] != 'INCOMPLETE':
                raise ValueError('Completion may not replace an already returned task: ' + row['task'])
            rows[row['task']] = row
    return rows


def metrics(rows):
    walls = [r['wall_seconds'] for r in rows]
    usable = [v for v in walls if isinstance(v, (int, float)) and math.isfinite(v) and v >= 0]
    traces = [r['trace_counters'] for r in rows if r['trace_counters'] is not None]
    return {'tasks': len(rows), 'resolved': sum(r['resolved'] for r in rows),
            'timeouts': sum(r['timeout'] for r in rows),
            'outcomes': dict(Counter(r['outcome'] for r in rows)),
            'mean_task_minutes': statistics.mean(usable) / 60 if len(usable) == len(rows) and usable else None,
            'timing_coverage': len(usable), 'trace_coverage': len(traces),
            **{key: sum(t[key] for t in traces) for key in ('trace_calls', 'schema_invalid_calls', 'identical_repeated_calls')}}


def paired(control, candidate, expected):
    valid = [t for t in expected if t in control and t in candidate and
             all(arm[t]['outcome'] not in ('INCOMPLETE', 'ERROR') for arm in (control, candidate))]
    counts = Counter()
    for task in valid:
        counts['wins' if candidate[task]['resolved'] and not control[task]['resolved'] else
               'losses' if control[task]['resolved'] and not candidate[task]['resolved'] else 'ties'] += 1
    left, right = metrics([control[t] for t in valid]), metrics([candidate[t] for t in valid])
    ratio = (right['mean_task_minutes'] / left['mean_task_minutes']
             if left['mean_task_minutes'] and right['mean_task_minutes'] is not None else None)
    full = len(valid) == len(expected)
    return {'scheduled': len(expected), 'completed_pairs': len(valid),
            'missing': [t for t in expected if t not in candidate],
            'incomplete_or_error': [t for t in expected if t in candidate and candidate[t]['outcome'] in ('ERROR', 'INCOMPLETE')],
            'wins': counts['wins'], 'losses': counts['losses'], 'ties': counts['ties'],
            'control_31b': left, 'candidate_12b': right,
            'mean_task_time_ratio_12b_over_31b': ratio,
            'full_panel_complete': full,
            'resolved_gate': full and right['resolved'] >= left['resolved'],
            'timing_gate': full and ratio is not None and ratio <= 0.8,
            'normal_upload_qualified': False,
            'upload_note': 'Evening selection criteria are not a complete paired repeat and disjoint validation gate; any upload still requires explicit owner decision.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('segments', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((DAY / 'd-12b/plan.json').read_text())
    tools = json.loads((DAY / 'd-12b/tools.json').read_text())
    expected = plan['config']['tasks']
    control = BASE.read_arm([DAY / 'colab-attempt2-return-v12', DAY / 'colab-completion-evidence-v13'], 'v4-editguard', expected, tools)
    segments = [BASE.read_arm([path], plan['config']['bundles'][0], expected, tools) for path in args.segments]
    candidate = combine_missing_segments(segments)
    report = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'paired': paired({r['task']: r for r in control['rows']}, candidate, expected),
              'limitations': plan['limitations'], 'control': control, 'segments': segments}
    with args.output.open('x') as out:
        json.dump(report, out, indent=2)
    print(json.dumps(report['paired']))


if __name__ == '__main__':
    main()
