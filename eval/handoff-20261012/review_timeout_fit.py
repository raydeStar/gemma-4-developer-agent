"""Read a completed timing study; missing measurements never become free minutes."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assess_rows(rows, expected, projection, scale):
    """Retain every outcome, and evaluate the declared arithmetic without rounding."""
    ids = [row.get('instance_id') for row in rows]
    counts = Counter(ids)
    missing = sorted(set(expected) - set(ids))
    unexpected = sorted(str(iid) for iid in set(ids) - set(expected))
    duplicates = sorted(str(iid) for iid, count in counts.items() if count > 1)
    invalid_durations = []
    for row in rows:
        value = row.get('duration_seconds')
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            invalid_durations.append(row.get('instance_id'))
    errors = Counter(str(row['error']) for row in rows if row.get('error'))
    infrastructure_rows = [row.get('instance_id') for row in rows
                           if str(row.get('error') or '').startswith('Sandbox execution error:')]
    complete = not (missing or unexpected or duplicates or invalid_durations)
    result = {
        'scheduled': len(expected), 'returned': len(rows), 'distinct_returned': len(counts),
        'resolved_raw_returned': sum(bool(row.get('resolved')) for row in rows),
        'missing': missing, 'unexpected': unexpected, 'duplicates': duplicates,
        'invalid_durations': invalid_durations, 'complete_timing_rows': complete,
        'error_counts': dict(errors), 'infrastructure_error_rows': infrastructure_rows,
        'timeouts': sum('timeout' in str(row.get('error') or '').lower() for row in rows),
        'projections': {},
        'interpretation': 'Raw returned counts retain errors. Arithmetic gate is not upload authorization or promotion qualification.',
    }
    if not complete:
        result['decision'] = 'INCOMPLETE_TIMING; no upload-eligibility conclusion'
        return result
    minutes = [row['duration_seconds'] * scale / 60 for row in rows]
    for cap in (None, 4):
        values = minutes if cap is None else [min(value, cap) for value in minutes]
        total = (projection['hidden_task_count_assumption'] *
                 (statistics.mean(values) + projection['uncalibrated_overhead_minutes']) +
                 projection['startup_minutes']) / 60
        key = 'observed_fit5' if cap is None else 'counterfactual_fit4'
        result['projections'][key] = {
            'mean_hosted_equivalent_minutes': statistics.mean(values),
            'median_hosted_equivalent_minutes': statistics.median(values),
            'max_hosted_equivalent_minutes': max(values),
            'projected_hours_unrounded': total,
            'maximum_projected_hours': projection['maximum_projected_hours'],
            'arithmetic_gate_passes': total <= projection['maximum_projected_hours'],
            'counterfactual': cap is not None,
        }
    passes5 = result['projections']['observed_fit5']['arithmetic_gate_passes']
    passes4 = result['projections']['counterfactual_fit4']['arithmetic_gate_passes']
    result['decision'] = ('REVIEW_FIT5_ARCHIVE' if passes5 else
                          'PREPARE_MECHANICAL_FIT4_ARCHIVE' if passes4 else 'NEITHER_CAP_PASSES')
    if infrastructure_rows:
        result['decision'] = 'INFRASTRUCTURE_REVIEW_REQUIRED; arithmetic retained without eligibility claim'
    return result


def stable_runtime(identities):
    return {python: {key: value for key, value in identity.items() if key != 'captured_utc'}
            for python, identity in identities.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--plan', default=str(HERE / 'timeout-fit-owner-corrected-plan.json'))
    parser.add_argument('--selection', default=str(HERE / 'timeout-fit-owner-corrected-selection.json'))
    parser.add_argument('--output', default=str(HERE / 'timeout-guard-fit-review.json'))
    args = parser.parse_args()
    run = Path(args.run).resolve()
    plan_path = Path(args.plan)
    selection_path = Path(args.selection)
    plan = json.loads(plan_path.read_text())
    selection = json.loads(selection_path.read_text())
    record = json.loads((run / 'run.json').read_text())
    assert record.get('finished_utc'), 'Timing run is still active; keep the seal unbroken.'
    assert not record.get('aborted'), 'Aborted run requires explicit review.'
    assert selection['plan_sha256'] == sha(plan_path)
    assert record['label'] == plan['run_label'] and record['tasks'] == plan['tasks']
    assert record['bundle'].replace('\\', '/') == selection['candidate']
    for key, expected in plan['settings'].items():
        assert record[key] == expected, 'Settings drift: ' + key
    choice = plan['candidate_choices'][selection['choice']]
    assert choice['directory'] == selection['candidate'] and choice['members'] == selection['members']
    candidate = ROOT / choice['directory']
    actual = {p.relative_to(candidate).as_posix(): sha(p) for p in candidate.rglob('*') if p.is_file()}
    assert actual == choice['members'], 'Frozen candidate bytes changed.'
    assert sha(ROOT / plan['projection']['script']) == plan['projection']['sha256']
    baseline_path = ROOT / 'eval/dev-loop/20261012-0228-ts25-heldout-v4-r2/run.json'
    baseline = json.loads(baseline_path.read_text())
    assert stable_runtime(record['runtime_identities']) == stable_runtime(baseline['runtime_identities'])
    assert record['runtime_by_group'] == baseline['runtime_by_group']
    rows, references = [], []
    for path in sorted(run.rglob('task_results.jsonl')):
        references.append({'path': path.relative_to(ROOT).as_posix(), 'sha256': sha(path)})
        rows.extend(json.loads(line) for line in path.read_text().splitlines() if line.strip())
    review = assess_rows(rows, plan['tasks'], plan['projection'], plan['settings']['time_scale'])
    failed_groups = {name: group.get('exit_code') for name, group in record['groups'].items()
                     if group.get('exit_code') != 0}
    if failed_groups:
        review['decision'] = 'GROUP_FAILURE_REVIEW_REQUIRED; no upload-eligibility conclusion'
    review.update({
        'at_utc': datetime.now(timezone.utc).isoformat(), 'run': run.relative_to(ROOT).as_posix(),
        'run_sha256': sha(run / 'run.json'), 'plan_sha256': sha(plan_path),
        'selection_sha256': sha(selection_path), 'baseline_run_sha256': sha(baseline_path),
        'source_result_files': references, 'failed_groups': failed_groups,
        'projection_assumptions': plan['projection'], 'candidate': selection['candidate'],
        'comparison_control_raw': {'scheduled': 54, 'returned': 53, 'resolved': 11,
                                   'missing': ['sqlfluff_4753'], 'label': baseline['label']},
        'baseline_warning': 'Incomplete control; resolved count is reported, not the timing gate.',
        'runtime_comparison_ignores': ['captured_utc'],
        'upload_authorized': False, 'promotion_qualified': False,
    })
    with Path(args.output).open('x') as stream:
        json.dump(review, stream, indent=2, allow_nan=False)
    print(json.dumps({key: review[key] for key in ('decision', 'scheduled', 'returned', 'resolved_raw_returned',
                                                  'missing', 'error_counts', 'projections')}, indent=2))


if __name__ == '__main__':
    main()
