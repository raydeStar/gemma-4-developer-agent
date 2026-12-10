"""Freeze the owner's evening instructions and one-rule candidate without inference."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
RULE = 'Never send a tool call identical to an earlier one in this task; if a call gives the same result twice, change file, range or approach.'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    source = ROOT / 'submissions/v4-editguard'
    frozen = json.loads((ROOT / 'eval/day-20261013/a-freeze.json').read_text())['exact_engine_control_members']
    target = HERE / 'v4-repeatguard'
    target.mkdir(exist_ok=False)
    changes = {}
    for name, expected in frozen.items():
        path = source / name
        assert sha(path) == expected, name
        output = target / name
        output.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        if name == 'prompts/system.md':
            data = data.rstrip() + b'\n\n' + RULE.encode() + b'\n'
        output.write_bytes(data)
        changes[name] = {'baseline': expected, 'candidate': sha(output)}
    plan = json.loads((ROOT / 'eval/day-20261013/d-12b/plan.json').read_text())
    counts, tasks = Counter(), []
    for task in plan['config']['tasks']:
        repo = task.rsplit('_', 1)[0]
        if counts[repo] < 3:
            tasks.append(task)
            counts[repo] += 1
    assert len(tasks) == 12 and len(counts) == 4
    receipt = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'authorization': {'path': 'CODEX_COMMAND_2026-10-13-evening.md', 'sha256': sha(ROOT / 'CODEX_COMMAND_2026-10-13-evening.md')},
        'state': 'PREPARED_MODEL_SELECTION_PENDING',
        'repeatguard': {'rule': RULE, 'members': changes, 'model': 'Conditional on complete 12B paired readout; do not launch this placeholder.',
                       'screen_tasks': tasks, 'screen_repositories': dict(counts),
                       'selection': 'First three IDs per repository in the already exposed frozen 54-task order; fixed before repeatguard outcomes.',
                       'baseline': 'Same selected model, unchanged editguard bundle; both arms contemporaneous.',
                       'purpose': 'Development screen: fewer exact repeated calls without solve regressions. Not disjoint validation.',
                       'decision': 'Keep for further testing only if complete, no protocol errors, solves >= paired baseline, repeats lower; otherwise record rejection or inconclusive.'},
        'completion': {'only_missing_tasks': True, 'extra_compute_cap_cu': 10, 'automatic_retry': False},
        'upload': {'hold_until_12b_readout': True, 'requires_owner_decision': True},
        'lora': {'old_locate_binding_superseded_for_future_generation': True, 'paid_generation': False,
                 'next_binding': 'Deploy candidate selected after the full paired readout; preserve the 202-task roster and all prior receipts.'},
        'bf_locate': 'PARKED; any future proposal must be one call and at most about 1500 output characters.',
        'docker': 'PARKED; read-only daemon check only.',
        'local_evidence': 'Timing projections and smoke tests only; keep/drop decisions require exact-engine evidence.'
    }
    with (HERE / 'evening-plan.json').open('x') as out:
        json.dump(receipt, out, indent=2)
    print(json.dumps({'state': receipt['state'], 'repeatguard_tasks': tasks, 'changed_member': 'prompts/system.md'}))


if __name__ == '__main__':
    main()
