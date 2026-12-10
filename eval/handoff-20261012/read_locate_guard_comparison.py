"""Describe the frozen locate run against guard-only after both have finished."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from read_local_comparison import ROOT, HERE, aggregate, heldout_compare, sha, stable_runtime


def unique_results(directory):
    """A duplicate result is a broken cup, not an invitation to hide the first."""
    rows, references = {}, []
    for path in sorted(directory.rglob('task_results.jsonl')):
        references.append({'path': path.relative_to(ROOT).as_posix(), 'sha256': sha(path)})
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            iid = row['instance_id']
            if iid in rows:
                raise ValueError('Duplicate task result: ' + iid)
            rows[iid] = row
    return rows, references


def first_locate_call(trace):
    """Inspect only tool metadata; retrieval output does not enter the report."""
    step = next((step for step in trace.get('steps', []) if step.get('tool_calls')), None)
    if step is None:
        return 'NO_TOOL_CALL'
    calls = step['tool_calls']
    call = calls[0]
    args = call.get('arguments') or {}
    if not isinstance(args, dict) or call.get('function_name') != 'run_skill_script':
        return 'FIRST_TOOL_NOT_LOCATE'
    if args.get('skill_name') != 'locate' or args.get('file_path') != 'scripts/locate.py':
        return 'FIRST_TOOL_NOT_LOCATE'
    if len(calls) != 1:
        return 'LOCATE_FIRST_MULTIPLE_CALLS_OBSERVATION_AMBIGUOUS'
    try:
        observation = json.loads((step.get('observation') or {}).get('content', ''))
    except (ValueError, TypeError):
        return 'LOCATE_FIRST_OBSERVATION_UNKNOWN'
    if not isinstance(observation, dict):
        return 'LOCATE_FIRST_OBSERVATION_UNKNOWN'
    return 'LOCATE_FIRST_SUCCESS' if observation.get('status') == 'success' else 'LOCATE_FIRST_NOT_CONFIRMED_SUCCESS'


def validate_run(record, plan):
    assert record.get('finished_utc'), 'Do not judge a still-running panel'
    assert record['tasks'] == plan['tasks']
    assert record['bundle'].replace('\\', '/') == plan['candidate']
    for key, value in plan['settings'].items():
        assert record[key] == value, 'Settings drift: ' + key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    locate_plan = json.loads((HERE / 'locate-plan.json').read_text())
    guard_plan = json.loads((HERE / 'editguard-plan.json').read_text())
    assert locate_plan['tasks'] == guard_plan['tasks']
    assert locate_plan['settings'] == guard_plan['settings']
    prior = json.loads((HERE / 'editguard-readout.json').read_text())
    guard_dir = Path(prior['candidate'])
    locate_dir = Path(heldout_compare.run_dir(args.run))
    ga = json.loads((guard_dir / 'run.json').read_text())
    lo = json.loads((locate_dir / 'run.json').read_text())
    validate_run(ga, guard_plan)
    validate_run(lo, locate_plan)
    assert sha(guard_dir / 'run.json') == prior['candidate_run_sha256']
    assert stable_runtime(ga['runtime_identities']) == stable_runtime(lo['runtime_identities'])
    assert ga['runtime_by_group'] == lo['runtime_by_group']
    assert ga['server_cmd'] == lo['server_cmd']
    for plan in (guard_plan, locate_plan):
        directory = ROOT / plan['candidate']
        assert {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob('*') if p.is_file()} == plan['candidate_members']
    gr, gr_refs = unique_results(guard_dir)
    lr, lr_refs = unique_results(locate_dir)
    assert set(gr) <= set(guard_plan['tasks']) and set(lr) <= set(locate_plan['tasks'])
    _, gt = heldout_compare.load(str(guard_dir))
    _, lt = heldout_compare.load(str(locate_dir))
    common = sorted(gr.keys() & lr.keys())
    paired = [{'task': iid, 'guard_resolved': bool(gr[iid].get('resolved')),
               'locate_resolved': bool(lr[iid].get('resolved')),
               'guard_error': gr[iid].get('error'), 'locate_error': lr[iid].get('error')}
              for iid in common]
    first_calls = {iid: first_locate_call(lt[iid]) if iid in lt else 'MISSING_TRACE' for iid in sorted(lr)}
    report = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Predeclared descriptive guard-only comparison. Does not change the primary pass2 decision rule.',
        'guard_run': guard_dir.relative_to(ROOT).as_posix(), 'locate_run': locate_dir.relative_to(ROOT).as_posix(),
        'guard_run_sha256': sha(guard_dir / 'run.json'), 'locate_run_sha256': sha(locate_dir / 'run.json'),
        'source_result_files': gr_refs + lr_refs, 'scheduled_each': len(locate_plan['tasks']),
        'returned': {'guard': len(gr), 'locate': len(lr)}, 'matched_returned': len(common),
        'missing_guard': sorted(set(guard_plan['tasks']) - gr.keys()),
        'missing_locate': sorted(set(locate_plan['tasks']) - lr.keys()),
        'matched': {'guard': aggregate(gr, gt, common), 'locate': aggregate(lr, lt, common)},
        'by_repository': {repo: {'guard': aggregate(gr, gt, ids), 'locate': aggregate(lr, lt, ids)}
                          for repo in sorted({iid.split('_')[0] for iid in common})
                          for ids in [[iid for iid in common if iid.startswith(repo + '_')]]},
        'raw_paired_wins': [r['task'] for r in paired if r['locate_resolved'] and not r['guard_resolved']],
        'raw_paired_losses': [r['task'] for r in paired if r['guard_resolved'] and not r['locate_resolved']],
        'paired_outcomes': paired, 'locate_first_tool_counts': dict(Counter(first_calls.values())),
        'locate_first_tool_by_task': first_calls,
        'group_outcomes': {'guard': ga['groups'], 'locate': lo['groups']},
        'aborted': {'guard': ga.get('aborted'), 'locate': lo.get('aborted')},
        'metric_caveats': [
            'Inherited heldout_compare metrics are retained unchanged. Spiral calls count identical consecutive calls, not necessarily failures.',
            'Inherited first-edit detection recognizes selected error strings; it is a trace proxy, not an independent proof of successful file modification.',
            'Raw paired counts retain error rows. All errors, missing results, missing traces and failed groups require separate interpretation.',
            'Sequential local llama.cpp runs, not a contemporaneous or repeated vLLM comparison. Verification cap240s differs from hosted300s.',
            'Locate changes retrieval skills and workflow relative to guard-only; this does not isolate one algorithmic ingredient.',
        ],
        'promotion_qualified': False, 'upload_authorized': False,
    }
    with (HERE / 'locate-versus-guard-readout.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: report[k] for k in ('returned', 'matched_returned', 'matched', 'raw_paired_wins',
                                            'raw_paired_losses', 'locate_first_tool_counts')}, indent=2))
    print('The guard and the guide have separate entries in the ledger.')


if __name__ == '__main__':
    main()
