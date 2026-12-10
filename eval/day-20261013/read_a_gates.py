"""Read day-A evidence without running models or changing a candidate.

This reports the owner's exploratory gates, never normal promotion eligibility.
Run after both local panels and the downloaded Colab panel have terminated:
python read_a_gates.py --candidate <local-run> --colab <download-root> --output <new-json>
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CALIBRATION = ROOT / 'eval/dev-loop/20261013-1342-ts25-heldout-budgetfit-calibration-20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            raise ValueError('Duplicate result: ' + str(identity))
        result[identity] = row
    return result


def outcome(row):
    """Keep clean solver budget exhaustion as failure; unfamiliar errors require review."""
    if row.get('skipped'):
        return 'INCOMPLETE'
    if row.get('exception'):
        return 'ERROR'
    error = row.get('error') or row.get('error_message')
    if error:
        if str(error).startswith('Agent exceeded session timeout (') and row.get('resolved') is False:
            return 'FAIL_TIMEOUT'
        if re.fullmatch(r'Agent exceeded turns budget \([0-9]+ turns\)', str(error)) and row.get('resolved') is False:
            return 'FAIL_TURN_BUDGET'
        return 'ERROR_REQUIRES_REVIEW'
    if row.get('resolved') is True:
        return 'PASS'
    if row.get('resolved') is False:
        return 'FAIL'
    return 'INCOMPLETE'


def stats(rows):
    counts = Counter(outcome(row) for row in rows)
    return {'returned': len(rows), 'resolved': sum(row.get('resolved') is True for row in rows),
            'unambiguous_passes': counts['PASS'], 'outcomes': dict(counts),
            'error_counts': dict(Counter(str(row.get('error') or row.get('error_message') or row.get('exception'))
                                        for row in rows if row.get('error') or row.get('error_message') or row.get('exception')))}


def complete_rows(rows, expected):
    return set(rows) == set(expected) and all(outcome(row) in ('PASS', 'FAIL', 'FAIL_TIMEOUT', 'FAIL_TURN_BUDGET') for row in rows.values())


def projection(rows, cap=None):
    """Exact arithmetic of project_hosted_time.py --tasks129 --overhead1 --scale2.5."""
    durations = [row.get('duration_seconds') for row in rows]
    if not durations or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in durations):
        raise ValueError('Every task needs a positive finite duration; missing time is not zero time')
    minutes = [duration * 2.5 / 60 for duration in durations]
    if cap is not None:
        minutes = [min(value, cap) for value in minutes]
    return (129 * (statistics.mean(minutes) + 1) + 8) / 60


def local(directory, expected):
    record = json.loads((directory / 'run.json').read_text())
    if not record.get('finished_utc'):
        raise ValueError('Local panel still running: ' + str(directory))
    files = sorted(directory.rglob('task_results.jsonl'))
    rows = unique([json.loads(line) for path in files for line in path.read_text().splitlines() if line.strip()],
                  lambda row: row['instance_id'])
    meta = unique(record.get('results', []), lambda row: row['instance_id'])
    for iid, row in rows.items():
        if iid not in meta or any(meta[iid].get(key) != row.get(key) for key in ('resolved', 'error', 'duration_seconds')):
            raise ValueError('Run summary disagrees with source results: ' + iid)
    groups = record.get('groups', {})
    valid = (record.get('tasks') == expected and not record.get('aborted') and bool(groups)
             and all(group.get('exit_code') == 0 for group in groups.values())
             and complete_rows(rows, expected) and set(meta) == set(rows))
    return record, rows, {'valid_complete_panel': valid, 'stats': stats(list(rows.values())),
        'missing': sorted(set(expected) - rows.keys()), 'unexpected': sorted(rows.keys() - set(expected)),
        'sources': {str(path.relative_to(ROOT)): sha(path) for path in [directory / 'run.json', *files]}}


def stable_runtime(identities):
    return {name: {key: value for key, value in identity.items() if key != 'captured_utc'}
            for name, identity in identities.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--colab', type=Path, required=True)
    parser.add_argument('--colab-prior', type=Path,
                        help='Preserved version-12 evidence when reading the approved completion segment')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((HERE / 'a-freeze.json').read_text())
    tasks = plan['tasks']
    ar, a, calibration = local(CALIBRATION, tasks)
    cr, c, candidate = local(args.candidate.resolve(), tasks)
    for path, key in (('ext-budgetfit-v5', 'calibration_members'), ('v4-locate-guard', 'candidate_members'),
                      ('v4-editguard', 'exact_engine_control_members')):
        directory = ROOT / 'submissions' / path
        actual = {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob('*')
                  if p.is_file() and '__pycache__' not in p.parts}
        if actual != plan[key]:
            raise ValueError('Frozen bundle changed: ' + path)
    if sha(ROOT / plan['archive']) != plan['archive_sha256']:
        raise ValueError('Archive changed')
    settings = ('harness', 'time_scale', 'budgets', 'engine', 'mtp', 'compaction', 'chat_template',
                'concurrency', 'thinking_budget', 'server_cmd', 'runtime_by_group')
    same_local = (all(ar.get(key) == cr.get(key) for key in settings)
                  and ar['harness'] == '0213live' and ar['time_scale'] == 2.5
                  and stable_runtime(ar['runtime_identities']) == stable_runtime(cr['runtime_identities']))
    remote_path = args.colab / 'summary.json'
    segmented = None
    if args.colab_prior:
        from colab_segments import read_completion
        remote, segmented = read_completion(args.colab_prior, args.colab, HERE, plan)
    else:
        remote = json.loads(remote_path.read_text())
    config = remote['config']
    stage = json.loads((HERE / 'colab-config-v3.json').read_text())
    remote_config_matches = all(config.get(key) == stage[key] for key in
        ('tasks', 'bundles', 'concurrency', 'task_parallel', 'time_scale', 'model_handle', 'max_bench_minutes'))
    pairs = unique(remote.get('runs', []), lambda row: (row['task'], row['bundle']))
    arms = {name: {iid: row for (iid, bundle), row in pairs.items() if bundle == name} for name in stage['bundles']}
    groups = remote.get('groups', {})
    remote_complete = (bool(remote.get('finished')) and not remote.get('errors') and bool(groups)
        and all(group.get('returncode') == 0 for group in groups.values()) and remote_config_matches
        and len(pairs) == len(tasks) * 2 and all(complete_rows(rows, tasks) for rows in arms.values()))
    identity_path = args.colab / 'runtime-identity.json'
    identity = json.loads(identity_path.read_text())
    expected_identity = json.loads((HERE / 'colab-return/runtime-identity.json').read_text())
    identity_matches = (identity == expected_identity and remote.get('env', {}).get('package_versions') == identity['packages'])
    remote_roots = [args.colab] + ([args.colab_prior] if args.colab_prior else [])
    stalls = [str(path) for root in remote_roots for path in root.rglob('stall_dumps.txt')]
    logs = [path for root in remote_roots for path in root.rglob('*.log') if path.name in ('bench.log', 'console.log')]
    stall_markers = [str(path) for path in logs if 'WATCHDOG stall dump written' in path.read_text(errors='replace')]
    gate_a = remote_complete and identity_matches and bool(remote.get('server', {}).get('startup_seconds')) and not stalls and not stall_markers
    remote_stats = {name: stats(list(rows.values())) for name, rows in arms.items()}
    gate_b = remote_complete and remote_stats['v4-locate-guard']['resolved'] >= remote_stats['v4-editguard']['resolved']
    b = projection(list(a.values())) if calibration['valid_complete_panel'] else None
    projections = {str(cap or 8): projection(list(c.values()), cap) for cap in (None, 7, 6, 5)} if candidate['valid_complete_panel'] else {}
    selected_cap = next((cap for cap in (8, 7, 6, 5) if b is not None and str(cap) in projections and projections[str(cap)] <= .9 * b), None)
    local_score_gate = candidate['valid_complete_panel'] and candidate['stats']['resolved'] >= 13
    readout = {'at_utc': datetime.now(timezone.utc).isoformat(), 'scope': 'Owner day-A exploratory gates only',
        'scheduled_each': len(tasks), 'archive_sha256': plan['archive_sha256'],
        'calibration': calibration, 'candidate': candidate, 'same_local_runtime_settings': same_local,
        'colab': {'complete': remote_complete, 'runtime_identity_matches': identity_matches,
            'segmentation': segmented,
            'stats': remote_stats, 'stall_files': stalls, 'stall_log_markers': stall_markers,
            'sources': {str(path): sha(path) for path in (remote_path, identity_path)},
            'paired_wins': [iid for iid in tasks if (iid in arms['v4-locate-guard'] and iid in arms['v4-editguard']
                and outcome(arms['v4-locate-guard'][iid]) == 'PASS' and outcome(arms['v4-editguard'][iid]) in ('FAIL', 'FAIL_TIMEOUT', 'FAIL_TURN_BUDGET'))],
            'paired_losses': [iid for iid in tasks if (iid in arms['v4-locate-guard'] and iid in arms['v4-editguard']
                and outcome(arms['v4-editguard'][iid]) == 'PASS' and outcome(arms['v4-locate-guard'][iid]) in ('FAIL', 'FAIL_TIMEOUT', 'FAIL_TURN_BUDGET'))]},
        'gate_a_no_freeze': gate_a, 'gate_b_resolved': gate_b, 'gate_local_13_of_54': local_score_gate,
        'B_hours_unrounded': b, 'candidate_hours_unrounded': projections, 'largest_fitting_cap_minutes': selected_cap,
        'cap_is_approximation': selected_cap is not None and selected_cap != 8,
        'ready_to_prepare_exploratory_request': bool(same_local and gate_a and gate_b and local_score_gate and selected_cap),
        'cap_bundle_change_still_required': selected_cap is not None and selected_cap != 8,
        'caveats': [
            *(['Colab evidence spans two owner-authorized allocations. The original interrupted pair remains in the record; its replacement is separately identified. This is not a single uninterrupted panel.'] if segmented else []),
            'Resolved counts preserve the evaluator flag even when a row also has an error; such errors separately block completeness pending review.',
            'Local timing uses the authorized 2.5 scale, one-minute per-task overhead and eight-minute startup assumptions; the relative projection is not a hosted runtime guarantee.',
            'The remote 28-call candidate versus 36-call control changes warning onset from 26 to 18 counted calls; this comparison does not isolate locate from budget-warning effects.',
            'Both configured runners use compaction threshold 14336; this does not independently establish the hosted scorer setting.'
        ],
        'normal_promotion_qualified': False, 'competition_upload_authorized': False}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(readout, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: readout[key] for key in ('gate_a_no_freeze', 'gate_b_resolved', 'gate_local_13_of_54',
        'B_hours_unrounded', 'candidate_hours_unrounded', 'largest_fitting_cap_minutes', 'ready_to_prepare_exploratory_request')}, indent=2))
    print('The ledger reports gates; it does not grant permission.')


if __name__ == '__main__':
    main()
