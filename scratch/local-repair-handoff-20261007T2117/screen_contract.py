"""CPU-only contract checks and adjudication for one frozen paired repair screen.

No task bodies, model calls, subprocesses, Docker, uploads or callbacks live here.
The butler counts repairs; a tidy failure still does not earn a victory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'tools/fast_tier_v6'))
from bundle_config import UniqueKeyLoader, load_bundle_budgets
import yaml
import zipfile

ARMS = ('B00', 'reproducer-fidelity-v1')
SCHEDULE = [
    ('rich_4006', 'B00', 17),
    ('rich_4006', 'reproducer-fidelity-v1', 17),
    ('fastapi_14786', 'reproducer-fidelity-v1', 17),
    ('fastapi_14786', 'B00', 17),
]


class ContractError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise ContractError(reason)


def artifact(ref):
    path = (ROOT / ref['path']).resolve()
    require(path.is_relative_to(ROOT.resolve()), 'Artifact outside workspace')
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ref['sha256'],
            'Artifact identity changed: ' + ref['path'])
    return path


def check(plan):
    """Verify the frozen comparison without importing any inference/evaluator code."""
    require(plan['hard_cap_seconds'] == 2700, 'The first-pass cap is 45 minutes')
    require(plan['automatic_retries'] == 0, 'Retries are not admitted')
    schedule = [(r['task_id'], r['arm'], r['seed']) for r in plan['schedule']]
    require(schedule == SCHEDULE, 'Four exact serial attempts required')
    require(len({r['attempt_id'] for r in plan['schedule']}) == 4, 'Duplicate attempt identity')
    forbidden = {'budget_overrides', 'budgets', 'timeout_seconds', 'max_tool_calls', 'max_time_minutes', 'max_turns'}
    require(not forbidden.intersection(plan),
            'Episode limits must come from candidate eval_config.yaml')
    require(all(not forbidden.intersection(r) for r in plan['schedule']),
            'Per-attempt budget overrides forbidden')
    require(set(plan['bundles']) == set(ARMS), 'Only the frozen baseline and challenger')
    configs, raws, resolved = {}, {}, {}
    for arm, bundle in plan['bundles'].items():
        path = artifact(bundle['archive'])
        with zipfile.ZipFile(path) as archive:
            require(archive.namelist() == ['agent.yaml', 'eval_config.yaml'], 'Unexpected bundle members')
            raw = {name: archive.read(name) for name in archive.namelist()}
        for name, digest in bundle['member_sha256'].items():
            require(hashlib.sha256(raw[name]).hexdigest() == digest, 'Bundle member changed')
        configs[arm] = yaml.load(raw['agent.yaml'], Loader=UniqueKeyLoader)
        raws[arm] = raw
        resolved[arm] = load_bundle_budgets(path)
    changed = {key for key in set(configs[ARMS[0]]) | set(configs[ARMS[1]])
               if configs[ARMS[0]].get(key) != configs[ARMS[1]].get(key)}
    require(changed == {'instruction'}, 'Exactly one instruction field may differ')
    require(configs[ARMS[1]]['instruction'] == configs[ARMS[0]]['instruction'] + ' ' + plan['instruction_addition'],
            'Instruction differs from the frozen hypothesis')
    require(raws[ARMS[0]]['eval_config.yaml'] == raws[ARMS[1]]['eval_config.yaml'],
            'Evaluation bytes must be identical')
    require(resolved[ARMS[0]] == resolved[ARMS[1]], 'Resolved episode budgets differ')
    policy = json.loads(artifact(plan['policy']).read_bytes())
    tasks = {t['task_id']: t for t in plan['tasks']}
    require(set(tasks) == {'rich_4006', 'fastapi_14786'}, 'Two frozen development tasks required')
    require(len({t['repository'] for t in tasks.values()}) == 2, 'Two repositories required')
    require(not set(tasks) & set(policy['excluded_task_ids']), 'Known-excluded task')
    for task in tasks.values():
        require(task['fresh_validation'] is False and task['prior_exposure'] == 'CONSUMED_DESIGN_EXPOSED',
                'Reused tasks cannot be called fresh')
        receipt = json.loads(artifact(task['historical_verifier_receipt']).read_bytes())
        require(receipt['qualified'] is True and receipt['unchanged']['resolved'] is False
                and receipt['reference']['resolved'] is True, 'Historical verifier controls do not discriminate')
        artifact(task['historical_verifier_manifest'])
    for ref in plan['evidence_sources']:
        artifact(ref)
    blockers = []
    if plan['normal_admission']['total'] < 18 or min(plan['normal_admission']['dimensions'].values()) < 3:
        blockers.append('NORMAL_HOT_SCREEN_RUBRIC_NOT_MET')
    for name in ('current_runtime_receipt', 'current_evaluator_receipt', 'current_task_binding_receipt',
                 'opaque_exclusion_attestation', 'complete_metadata_reconciliation',
                 'candidate_compile_receipt', 'screen_compute_authorization'):
        if plan['prerequisites'].get(name) is None:
            blockers.append(name.upper() + '_MISSING')
        else:
            artifact(plan['prerequisites'][name])
    return {'status': 'CPU_CONTRACT_VALID', 'repair_execution': 'NOT_READY_TO_TEST' if blockers else 'REVIEW_REQUIRED',
            'resolved_episode_budgets': resolved, 'changed_fields': sorted(changed),
            'scheduled_attempts': 4, 'distinct_tasks': 2, 'repositories': 2,
            'blockers': blockers, 'model_requests': 0, 'graders': 0, 'uploads': 0}


def adjudicate(plan, rows):
    """Treat infrastructure, actual repair losses and missing measurements separately."""
    expected = {r['attempt_id']: r for r in plan['schedule']}
    by_id = {r['attempt_id']: r for r in rows}
    require(len(by_id) == len(rows) and set(by_id) <= set(expected), 'Duplicate or unplanned result')
    for attempt, row in by_id.items():
        require(all(row[key] == expected[attempt][key] for key in ('task_id', 'arm', 'seed')), 'Mismatched result identity')
        require(row['status'] in {'PASS', 'FAIL', 'ERROR', 'INCOMPLETE', 'UNVERIFIED'}, 'Unknown outcome class')
        if row['status'] in {'PASS', 'FAIL'}:
            require(row.get('grade_verified') is True, 'A repair verdict requires its verifier receipt')
    missing = sorted(set(expected) - set(by_id))
    infra = sorted(r['attempt_id'] for r in rows if r['status'] in {'ERROR', 'INCOMPLETE', 'UNVERIFIED'})
    pairs, cost_failures, missing_costs = [], [], []
    for tid in ('rich_4006', 'fastapi_14786'):
        arms = {r['arm']: r for r in rows if r['task_id'] == tid and r['status'] in {'PASS', 'FAIL'}}
        if set(arms) != set(ARMS):
            continue
        base, candidate = (arms[a] for a in ARMS)
        bp, cp = base['status'] == 'PASS', candidate['status'] == 'PASS'
        outcome = 'WIN' if cp and not bp else 'LOSS' if bp and not cp else 'TIE'
        pairs.append({'task_id': tid, 'outcome': outcome})
        if bp and cp:
            for metric in ('solve_wall_seconds', 'physical_model_calls', 'completion_tokens'):
                b, c = base.get(metric), candidate.get(metric)
                if (type(b) not in (int, float) or type(c) not in (int, float)
                        or not math.isfinite(b) or not math.isfinite(c) or b < 0 or c < 0):
                    missing_costs.append(tid + ':' + metric)
                elif c > 1.25 * b:
                    cost_failures.append(tid + ':' + metric)
    loss = any(p['outcome'] == 'LOSS' for p in pairs)
    win = any(p['outcome'] == 'WIN' for p in pairs)
    protocol = [r['attempt_id'] for r in rows if r.get('protocol_or_context_error') is True]
    if loss:
        decision = 'REJECT_REPAIR_REGRESSION'
    elif missing or infra or len(pairs) != 2 or missing_costs:
        decision = 'INCOMPLETE_NO_EXPANSION'
    elif protocol or cost_failures:
        decision = 'REJECT_CONTRACT_OR_COST'
    elif not win:
        decision = 'NO_RESOLVED_GAIN_NO_EXPANSION'
    else:
        decision = 'FIRST_PASS_CLEARS_REQUEST_EXACT_REPEAT'
    return {'decision': decision, 'pairs': pairs, 'missing_attempts': missing,
            'infrastructure_or_unverified_attempts': infra, 'missing_joint_success_costs': missing_costs,
            'cost_guard_failures': cost_failures, 'protocol_or_context_errors': protocol,
            'promotion': 'NOT_AUTHORIZED', 'automatic_retries': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['check', 'adjudicate'])
    parser.add_argument('--manifest', type=Path, default=HERE / 'paired-screen.json')
    parser.add_argument('--receipts', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.manifest.read_bytes())
    result = check(plan)
    if args.operation == 'adjudicate':
        require(args.receipts is not None, '--receipts required')
        result['adjudication'] = adjudicate(plan, json.loads(args.receipts.read_bytes()))
    print(json.dumps(result, indent=2))
    print('CPU only. The repair verdict still awaits a repair.', file=sys.stderr)


if __name__ == '__main__':
    main()
