"""Freeze the owner's budget comparison before its first timing result."""
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def members(directory):
    return {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob('*') if p.is_file()}


def main():
    plan_path = HERE / 'timeout-fit-plan.json'
    target = ROOT / 'submissions/v4-guard-fit5'
    assert not plan_path.exists(), 'Existing plan must not be overwritten.'
    guard_plan = json.loads((HERE / 'editguard-plan.json').read_text())
    base = ROOT / guard_plan['control']
    guard = ROOT / guard_plan['candidate']
    assert members(base) == guard_plan['control_members']
    assert members(guard) == guard_plan['candidate_members']
    fit = ROOT / 'submissions/v4-fit5'
    assert set(members(base)) == set(members(fit))
    changed = [name for name in members(base) if sha(base / name) != sha(fit / name)]
    assert sorted(changed) == ['DERIVED_FROM.md', 'eval_config.yaml', 'prompts/system.md']
    changes = {
        'eval_config.yaml': [(b'max_tool_calls: 36', b'max_tool_calls: 28'),
                             (b'max_time_minutes: 8', b'max_time_minutes: 5')],
        'prompts/system.md': [(b'## Budget: 36 tool calls, 8 minutes', b'## Budget: 28 tool calls, 5 minutes'),
                              (b'You have at most 36 tool calls and 8 minutes', b'You have at most 28 tool calls and 5 minutes'),
                              (b'after your 28th tool call.', b'after your 20th tool call.')],
    }
    for name, pairs in changes.items():
        expected = (base / name).read_bytes()
        for old, new in pairs:
            assert expected.count(old) == 1
            expected = expected.replace(old, new)
        assert expected == (fit / name).read_bytes(), name + ' differs beyond the authorized budget changes'
    existing_target = target.exists()
    if not existing_target:
        shutil.copytree(guard, target)
    assert set(members(guard)) == set(members(target))
    for name, pairs in changes.items():
        content = (guard / name).read_bytes()
        for old, new in pairs:
            assert content.count(old) == 1
            content = content.replace(old, new)
        if existing_target:
            assert (target / name).read_bytes() == content, 'Incomplete target differs from planned bytes'
        else:
            (target / name).write_bytes(content)
    for name in members(guard):
        if name not in changes:
            assert sha(guard / name) == sha(target / name)
    for name in changes:
        assert (target / name).read_bytes().count(b'\r\n') == (guard / name).read_bytes().count(b'\r\n')
    settings = json.loads(json.dumps(guard_plan['settings']))
    settings['budgets']['max_tool_calls'] = 28
    settings['budgets']['max_time_minutes'] = 2.0
    brief = Path(r'C:\Users\Ayric\.codex\attachments\b789bb75-9c91-4d47-8db0-fb472b3b8451\Pasted text.txt')
    projector = ROOT / 'dev/loop/project_hosted_time.py'
    shutil.copyfile(projector, HERE / 'project_hosted_time.owner-brief.py')
    plan = {
        'frozen_utc': datetime.now(timezone.utc).isoformat(), 'status': 'frozen_before_timing_run',
        'authorization': {'source': str(brief), 'sha256': sha(brief), 'scope': 'Local timing run and package preparation; separate explicit upload approval required.'},
        'candidate_choices': {'guard_signal_pass': {'directory': target.relative_to(ROOT).as_posix(), 'members': members(target)},
                              'otherwise': {'directory': fit.relative_to(ROOT).as_posix(), 'members': members(fit)}},
        'fit5_source_review': 'Three prompt lines and two eval lines changed; DERIVED_FROM.md also has a provenance preface. Initial preparation stopped before copying when it detected that third changed file. The provenance preface is not runtime evidence that5min is safe.',
        'preparation_recovery': 'A second CPU preparation stopped after copying due to a settings key typo (budget versus budgets). All existing candidate bytes were verified against the planned transformation before completing the plan; no inference attempt occurred.',
        'selection_rule': 'Use the completed guard readout matched_signal_passes_prepared_rule, with all54 candidate results returned and no abort; otherwise use v4-fit5. Preserve all errors and missing baseline row. No new task outcomes used to change prompts.',
        'guard_readout': 'eval/handoff-20261012/editguard-readout.json',
        'tasks': guard_plan['tasks'], 'scheduled_runs': len(guard_plan['tasks']),
        'settings': settings, 'run_label': 'ts25-heldout-timefit5-r1',
        'estimated_local_hours': [2, 3], 'external_compute_cost': 0,
        'projection': {'script': projector.relative_to(ROOT).as_posix(), 'sha256': sha(projector),
                       'hidden_task_count_assumption': 129, 'uncalibrated_overhead_minutes': 2,
                       'startup_minutes': 8, 'maximum_projected_hours': 10.5,
                       'fallback': 'If5min fails, make the same candidate4min with matching prompt budget text and project existing timing data with --cap4. No new inference without a new request.',
                       'caveats': ['duration_seconds includes local setup and verification, so multiplying all of it by time_scale then adding overhead is not a calibrated agent-time estimate.',
                                   'Clipping an existing run at4min is a counterfactual timing heuristic, not observed completion or solve evidence for the4min candidate.',
                                   'Unknown or missing results must not be treated as zero-cost runs; incomplete timings cannot establish upload eligibility.',
                                   'No public score, task mix or end-to-end runtime equivalence is established by this projection.']},
        'next_local_job': 'Frozen bf-locate after timing; one local model job at a time; daytime launch only.',
        'automatic_retries': False, 'upload_authorized': False, 'promotion_authorized': False,
    }
    with plan_path.open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    with (HERE / 'timeout-fit.diff').open('x', encoding='utf-8') as stream:
        for name in changes:
            stream.writelines(difflib.unified_diff((guard / name).read_text().splitlines(True),
                                                  (target / name).read_text().splitlines(True),
                                                  fromfile='v4-editguard/' + name, tofile='v4-guard-fit5/' + name))
    print('Two frozen choices, one timing run. No extra dragon is booked.')


if __name__ == '__main__':
    main()
