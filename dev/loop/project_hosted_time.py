"""CPU-only hosted runtime projection from local JSONL or a Colab summary.

Historical local defaults: 120/129 tasks, scale 2.5, 1/2 min overhead.
Today's complete Colab arm: summary.json --bundle NAME --expected-tasks 54
--tasks 50 --scale 1 --overhead 0 --limit-minutes 250 --enforce --json
Colab wall_seconds includes setup/verification. Its time_scale changes agent
budgets, not this conversion factor. A projection is not hardware parity.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]


def load_rows(source: Path, bundle: str | None = None):
    """Use one authoritative summary, never its nested copies as extra tasks."""
    if source.is_dir() and (source / 'summary.json').is_file():
        source = source / 'summary.json'
    if source.is_file() and source.suffix == '.json':
        data = json.loads(source.read_text(encoding='utf-8'))
        rows, field = data['runs'], 'wall_seconds'
        expected = data.get('config', {}).get('tasks')
    else:
        paths = [source] if source.is_file() else sorted(source.rglob('task_results.jsonl'))
        if not paths:
            raise ValueError(f'No task results in {source}')
        rows = [json.loads(line) for p in paths
                for line in p.read_text(encoding='utf-8').splitlines() if line.strip()]
        field, expected = 'duration_seconds', None
    if not isinstance(rows, list):
        raise ValueError('Expected a list of run rows')
    arms = {r.get('bundle') for r in rows}
    if bundle is not None:
        rows = [r for r in rows if r.get('bundle') == bundle]
    elif len(arms) > 1:
        raise ValueError('Multiple bundles: choose --bundle; do not mix arms')
    if not rows:
        raise ValueError('No rows for selected bundle')
    ids = [r.get('task') or r.get('instance_id') for r in rows]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError('Missing or duplicate task IDs; repeats need separate projections')
    if expected is not None and (len(expected) != len(set(expected)) or set(ids) != set(expected)):
        raise ValueError('Selected arm does not match complete configured task cohort')
    return rows, field


def project(rows, field, *, scale=2.5, task_counts=(120, 129), overheads=(1, 2),
            startup=8, limit=720, expected_tasks=None, cap=None):
    if not rows or (expected_tasks is not None and len(rows) != expected_tasks):
        raise ValueError(f'Expected {expected_tasks} tasks, observed {len(rows)}')
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(limit) or limit <= 0:
        raise ValueError('Scale and limit must be finite and positive')
    if not math.isfinite(startup) or startup < 0 or any(not math.isfinite(o) or o < 0 for o in overheads):
        raise ValueError('Startup and overhead must be finite and nonnegative')
    if not task_counts or any(n <= 0 for n in task_counts) or not overheads:
        raise ValueError('Task counts and overhead scenarios must be nonempty and valid')
    if cap is not None and (not math.isfinite(cap) or cap <= 0):
        raise ValueError('Cap must be finite and positive')
    minutes = []
    for row in rows:
        seconds = row.get(field)
        if (isinstance(seconds, bool) or not isinstance(seconds, (int, float))
                or not math.isfinite(seconds) or seconds <= 0):
            raise ValueError(f"Missing/invalid {field} for {row.get('task', row.get('instance_id'))}")
        if row.get('skipped') or row.get('exception'):
            raise ValueError('Incomplete or infrastructure-error rows cannot satisfy runtime gate')
        value = seconds * scale / 60
        minutes.append(min(value, cap) if cap is not None else value)
    mean = statistics.mean(minutes)
    scenarios = [{'tasks': n, 'overhead_minutes': over,
                  'projected_minutes': n * (mean + over) + startup,
                  'within_limit': n * (mean + over) + startup <= limit}
                 for n in task_counts for over in overheads]
    return {'observed_tasks': len(rows), 'duration_field': field, 'scale': scale,
            'mean_minutes': mean, 'median_minutes': statistics.median(minutes),
            'max_minutes': max(minutes), 'resolved': sum(r.get('resolved') is True for r in rows),
            'startup_minutes': startup, 'limit_minutes': limit, 'cap_minutes': cap,
            'scenarios': scenarios, 'passes': all(s['within_limit'] for s in scenarios)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run')
    ap.add_argument('--bundle')
    ap.add_argument('--expected-tasks', type=int)
    ap.add_argument('--cap', type=float, help='hypothetical re-cap; forbidden for an enforced gate')
    ap.add_argument('--tasks', default='120,129')
    ap.add_argument('--overhead', default='1,2')
    ap.add_argument('--scale', type=float, default=2.5)
    ap.add_argument('--startup-minutes', type=float, default=8)
    ap.add_argument('--limit-minutes', type=float, default=720)
    ap.add_argument('--enforce', action='store_true')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    try:
        if args.enforce and (args.cap is not None or not args.expected_tasks or args.expected_tasks <= 0):
            raise ValueError('Enforcement requires positive --expected-tasks and forbids hypothetical --cap')
        source = Path(args.run)
        if not source.exists():
            matches = sorted((ROOT / 'eval/dev-loop').glob(f'*-{args.run}'))
            if len(matches) != 1:
                raise ValueError('Run label is missing or ambiguous; specify exact path')
            source = matches[0]
        rows, field = load_rows(source, args.bundle)
        report = project(rows, field, scale=args.scale,
                         task_counts=tuple(int(v) for v in args.tasks.split(',')),
                         overheads=tuple(float(v) for v in args.overhead.split(',')),
                         startup=args.startup_minutes, limit=args.limit_minutes,
                         expected_tasks=args.expected_tasks, cap=args.cap)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        ap.error(str(exc))
    report.update(source=str(source), bundle=args.bundle)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{source}\nn={report['observed_tasks']} hosted-equivalent min/task: "
              f"mean {report['mean_minutes']:.2f}, median {report['median_minutes']:.2f}, "
              f"max {report['max_minutes']:.2f}; resolved {report['resolved']}")
        for scenario in report['scenarios']:
            verdict = 'within limit' if scenario['within_limit'] else 'OVER LIMIT'
            print(f"  tasks={scenario['tasks']} overhead={scenario['overhead_minutes']:g} min "
                  f"-> {scenario['projected_minutes']:.1f} min / {args.limit_minutes:g}: {verdict}")
        print('Projection only; the clock remains an unbribable butler.')
    return 1 if args.enforce and not report['passes'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
