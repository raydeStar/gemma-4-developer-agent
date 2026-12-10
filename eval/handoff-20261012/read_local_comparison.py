"""Close a frozen local comparison without losing missing or error outcomes."""
import argparse
import collections
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import statistics
import sys
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'dev/loop'))
import heldout_compare


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stable_runtime(identities):
    return {python: {key: value for key, value in identity.items() if key != 'captured_utc'}
            for python, identity in identities.items()}


def aggregate(results, traces, ids):
    rows = [results[iid] for iid in ids]
    stats = [heldout_compare.trace_stats(traces[iid]) for iid in ids if iid in traces]
    edits = [s['first_edit_idx'] for s in stats if s['first_edit_idx'] is not None]
    seconds = [s['first_edit_s'] for s in stats if s['first_edit_s'] is not None]
    return {
        'returned': len(ids), 'resolved': sum(bool(r.get('resolved')) for r in rows),
        'timeouts': sum('timeout' in str(r.get('error')) for r in rows),
        'zero_patch': sum((r.get('agent_patch_size') or 0) == 0 for r in rows),
        'rejected_edits': sum(s['rejected_edits'] for s in stats),
        'spiral_calls': sum(s['spiral_calls'] for s in stats),
        'first_successful_edit_median_call': statistics.median(edits) if edits else None,
        'first_successful_edit_median_seconds': statistics.median(seconds) if seconds else None,
        'missing_traces': sorted(set(ids) - traces.keys()),
        'error_counts': dict(collections.Counter(str(r['error']) for r in rows if r.get('error'))),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--kind', choices=['editguard', 'locate'], required=True)
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    plan_path = HERE / (args.kind + '-plan.json')
    plan = json.loads(plan_path.read_text())
    run = Path(heldout_compare.run_dir(args.run))
    baseline = Path(plan['baseline_run'])
    a = json.loads((baseline / 'run.json').read_text())
    b = json.loads((run / 'run.json').read_text())
    assert b.get('finished_utc'), 'Run is still active; no partial verdict.'
    assert a['tasks'] == b['tasks'] == plan['tasks']
    for key, value in plan['settings'].items():
        assert a[key] == b[key] == value, key
    assert stable_runtime(a['runtime_identities']) == stable_runtime(b['runtime_identities']), 'Runtime bytes or packages differ'
    assert a['runtime_by_group'] == b['runtime_by_group']
    for name, expected in plan['candidate_members'].items():
        assert sha(ROOT / plan['candidate'] / name) == expected, name
    for name, expected in plan['control_members'].items():
        assert sha(ROOT / plan['control'] / name) == expected, name
    ra, ta = heldout_compare.load(str(baseline))
    rb, tb = heldout_compare.load(str(run))
    common = sorted(set(ra) & set(rb))
    ma, mb = aggregate(ra, ta, common), aggregate(rb, tb, common)
    if args.kind == 'editguard':
        signal = (mb['rejected_edits'] < ma['rejected_edits']
                  and mb['spiral_calls'] < ma['spiral_calls']
                  and mb['resolved'] >= ma['resolved'] and mb['timeouts'] <= ma['timeouts'])
    else:
        signal = ((mb['resolved'] >= ma['resolved'] and mb['timeouts'] < ma['timeouts'])
                  or (mb['resolved'] > ma['resolved'] and mb['timeouts'] <= ma['timeouts']))
    by_repo = {}
    for repo in sorted({iid.split('_')[0] for iid in common}):
        ids = [iid for iid in common if iid.split('_')[0] == repo]
        by_repo[repo] = {'baseline': aggregate(ra, ta, ids), 'candidate': aggregate(rb, tb, ids)}
    paired = [{'instance_id': iid, 'baseline_resolved': bool(ra[iid].get('resolved')),
               'candidate_resolved': bool(rb[iid].get('resolved')),
               'baseline_error': ra[iid].get('error'), 'candidate_error': rb[iid].get('error'),
               'baseline_test_exit_code': ra[iid].get('test_exit_code'),
               'candidate_test_exit_code': rb[iid].get('test_exit_code')} for iid in common]
    outcome = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'kind': args.kind,
        'baseline': str(baseline), 'candidate': str(run), 'plan_sha256': sha(plan_path),
        'baseline_run_sha256': sha(baseline / 'run.json'), 'candidate_run_sha256': sha(run / 'run.json'),
        'runtime_identity_comparison_excludes': ['captured_utc'],
        'scheduled_each': len(plan['tasks']), 'common_returned': len(common),
        'missing_baseline': sorted(set(plan['tasks']) - ra.keys()),
        'missing_candidate': sorted(set(plan['tasks']) - rb.keys()),
        'baseline_all_returned': aggregate(ra, ta, sorted(ra)),
        'candidate_all_returned': aggregate(rb, tb, sorted(rb)),
        'matched': {'baseline': ma, 'candidate': mb}, 'by_repo': by_repo,
        'candidate_wins': [r['instance_id'] for r in paired if r['candidate_resolved'] and not r['baseline_resolved']],
        'candidate_losses': [r['instance_id'] for r in paired if r['baseline_resolved'] and not r['candidate_resolved']],
        'matched_signal_passes_prepared_rule': signal,
        'qualified_for_promotion': False,
        'fidelity': 'Local llama.cpp GGUF/MTP proxy; same recorded runtime as pass2. Verification cap240s, while staff says scorer300s. No automatic regrading or retry.',
        'metric_definition': 'Same heldout_compare definitions as frozen baseline. Raw returned-row counts; all error strings and missing attempts retained, no infrastructure outcome silently removed.',
        'group_outcomes': {'baseline': a['groups'], 'candidate': b['groups']},
        'paired_outcomes': paired,
    }
    output = HERE / (args.kind + '-readout.json')
    with output.open('x') as stream:
        json.dump(outcome, stream, indent=2)
    with (HERE / (args.kind + '-readout.txt')).open('x') as stream, redirect_stdout(stream):
        print('Scheduled each:', len(plan['tasks']), 'Common returned:', len(common))
        heldout_compare.summarize('pass2', ra, ta, common)
        heldout_compare.summarize(args.kind, rb, tb, common)
        print('Missing baseline:', outcome['missing_baseline'])
        print('Missing candidate:', outcome['missing_candidate'])
        print('Wins:', outcome['candidate_wins'], 'Losses:', outcome['candidate_losses'])
        print('Prepared matched signal:', signal, '; promotion qualification: false')
    print(json.dumps({k: outcome[k] for k in ['kind', 'scheduled_each', 'common_returned', 'matched',
                                             'missing_candidate', 'candidate_wins', 'candidate_losses',
                                             'matched_signal_passes_prepared_rule']}, indent=2))
    print('Comparison closed; the missing cups are still counted.')


if __name__ == '__main__':
    main()
