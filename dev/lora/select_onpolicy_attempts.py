"""CPU rejection selector for a frozen on-policy attempt ledger, never old teacher data.

The collector must bind exact wire captures and the official final verification to
each attempt. This selector is preparation; it does not create those observations.
"""
from collections import Counter, defaultdict
import json
from heldout_exclusions import is_heldout


def select(roster, attempts, identity, scheduled=3, max_kept=2, evidence_root=None):
    if scheduled not in (2, 3, 4) or not 1 <= max_kept <= scheduled:
        raise ValueError('Invalid frozen attempt count or per-task cap')
    eligible = {row['instance_id'] for row in roster if row['status'] == 'kept'}
    if any(row['status'] != 'kept' for row in roster):
        raise ValueError('Every scheduled task must pass repeated gold/empty controls')
    if len(eligible) != len(roster):
        raise ValueError('Duplicate roster task')
    if any(is_heldout(row) for row in roster):
        raise ValueError('Reserved material cannot enter the on-policy roster')
    required = {'model', 'bundle_sha256', 'runtime_sha256', 'tools_sha256'}
    if set(identity) != required or not all(identity.values()):
        raise ValueError('Exact model, bundle, runtime and tools are required')
    by_task = defaultdict(list)
    seen = set()
    for row in attempts:
        key = (row['task'], row['attempt'])
        if key in seen or row['task'] not in eligible or row['attempt'] not in range(1, scheduled + 1):
            raise ValueError('Duplicate, unknown or unplanned attempt')
        if row['identity'] != identity:
            raise ValueError('On-policy identity drift')
        if row['outcome'] not in ('PASS', 'FAIL', 'TIMEOUT', 'ERROR', 'INCOMPLETE'):
            raise ValueError('Unknown attempt outcome')
        seen.add(key)
        by_task[row['task']].append(row)
    report, kept = {}, []
    for task in sorted(eligible):
        rows = sorted(by_task[task], key=lambda row: row['attempt'])
        counts = Counter(row['outcome'] for row in rows)
        passed = []
        for row in rows:
            if row['outcome'] != 'PASS':
                continue
            verification = row['final_verification']
            if (verification['resolved'] is not True or verification['test_exit_code'] != 0
                    or verification['tests'] <= 0 or not verification['sha256']
                    or verification['agent_patch_sha256'] != row['agent_patch_sha256']):
                raise ValueError('Final verification is not a bound test pass')
            capture = row['wire_capture']
            if (capture['complete'] is not True or not capture['sha256']
                    or capture['origin'] != 'exact_request_response'
                    or capture['assistant_model'] != identity['model']
                    or capture['tools_sha256'] != identity['tools_sha256']):
                raise ValueError('Missing exact on-policy request/response capture')
            if evidence_root is not None:
                from onpolicy_artifacts import verify_attempt
                verify_attempt(evidence_root, row)
            passed.append(row)
        kept.extend(passed[:max_kept])  # Chronological, without shortest-success selection.
        report[task] = {'scheduled': scheduled, 'observed': len(rows), 'missing': scheduled - len(rows),
                        'outcomes': dict(counts), 'solves': len(passed), 'kept': min(len(passed), max_kept),
                        'solve_rate_per_scheduled_attempt': len(passed) / scheduled,
                        'timeouts': counts['TIMEOUT'], 'errors': counts['ERROR'],
                        'incomplete': counts['INCOMPLETE']}
    return kept, {'tasks': report, 'scheduled_attempts': len(roster) * scheduled,
                  'observed_attempts': len(attempts), 'kept_trajectories': len(kept),
                  'artifact_bytes_verified': evidence_root is not None,
                  'thought_loss': True, 'rendering': 'Exact request context plus its response; loss only on that response.'}


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--attempts', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--evidence-root', required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    attempts = [json.loads(line) for line in args.attempts.read_text().splitlines() if line.strip()]
    kept, report = select(manifest['roster'], attempts, manifest['identity'],
                          manifest['attempts_per_task'], manifest['max_kept_per_task'], args.evidence_root)
    with args.out.open('x') as output:
        json.dump({'selected_attempts': kept, 'accounting': report}, output, indent=2)
    print('Attempt accounting preserved. Successful guesses still need their receipts.')
