"""Audit real repeated controls before counting any task toward the on-policy pool."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'eval/onpolicy-20261013'
from heldout_exclusions import is_heldout


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_task(source, meta):
    if is_heldout(meta): raise ValueError('Reserved task in training admission')
    snapshot = source / 'snapshots' / (meta['instance_id'] + '.tgz')
    if sha(snapshot) != meta['snapshot_sha256']: raise ValueError('Snapshot drift')
    evidence = {}
    for arm, repetition in [('gold', 1), ('empty', 1), ('gold', 2), ('empty', 2)]:
        path = source / 'validation' / meta['instance_id'] / f'{arm}-{repetition}' / 'result.json'
        result = json.loads(path.read_text())
        observed = [r for r in meta['validations'] if r['arm'] == arm and r['repetition'] == repetition]
        if len(observed) != 1 or observed[0].get('process_wall_seconds', 999) >= 300:
            raise ValueError('Missing or slow process receipt')
        tests = [row for row in result.get('commands', []) if ' -m pytest ' in row['command']]
        if len(tests) != 1 or tests[0].get('tests', 0) <= tests[0].get('skipped', 0) or tests[0].get('errors', 0) != 0:
            raise ValueError('No clean real test observations')
        if result.get('error_message'): raise ValueError('Verifier error')
        if arm == 'gold':
            if result['resolved'] is not True or result['test_exit_code'] != 0:
                raise ValueError('Gold did not pass')
        elif result['resolved'] is not False or result['test_exit_code'] != 1 or tests[0].get('failures', 0) <= 0:
            raise ValueError('Empty patch did not fail with assertions')
        evidence[str(path.relative_to(ROOT))] = sha(path)
    return {'instance_id': meta['instance_id'], 'source_instance_id': meta['source_instance_id'],
            'repo': meta['repo'], 'base_commit': meta['base_commit'], 'source': str(source.relative_to(ROOT)),
            'snapshot_sha256': meta['snapshot_sha256'], 'status': 'kept', 'control_evidence': evidence}


def main():
    sources = [OUT / 'test-source-review', OUT / 'rebench-v2-review']
    admitted, failures, totals = [], [], {}
    for source in sources:
        intake = json.loads((source / 'intake.json').read_text())
        for rel, digest in intake['exclusion_inputs'].items():
            if sha(ROOT / rel) != digest: raise ValueError('Exclusion input changed: ' + rel)
        plan = json.loads((source / 'plan.json').read_text())
        if sha(source / 'source/tasks-all.jsonl') != plan['task_file_sha256']:
            raise ValueError('Frozen task source changed')
        if sha(source / 'source/metadata.json') != plan['roster_sha256']:
            raise ValueError('Frozen roster changed')
        frozen_metadata = json.loads((source / 'source/metadata.json').read_text())
        for expansion in sorted((source / 'source').glob('expansion-*')):
            expansion_plan = json.loads((expansion / 'plan.json').read_text())
            for name, digest in expansion_plan['source_files'].items():
                if sha(expansion / name) != digest: raise ValueError('Expansion source changed')
            frozen_metadata.extend(json.loads((expansion / 'metadata.json').read_text()))
        frozen = {r['instance_id']: r for r in frozen_metadata}
        rows = list((source / 'validation').glob('*/summary.json'))
        counts = Counter()
        for path in rows:
            meta = json.loads(path.read_text())
            if any(meta[key] != frozen[meta['instance_id']][key] for key in ('repo', 'base_commit', 'source_instance_id')):
                raise ValueError('Control metadata differs from frozen roster')
            counts[meta['status'] + ':' + meta['reason']] += 1
            if meta['status'] != 'kept': continue
            try: admitted.append(verify_task(source, meta))
            except (ValueError, KeyError, OSError) as error:
                failures.append({'task': meta['instance_id'], 'reason': str(error)})
        incomplete = [p.name for p in (source / 'validation').iterdir() if p.is_dir() and not (p / 'summary.json').exists()]
        totals[source.name] = {'completed_control_summaries': len(rows), 'counts': dict(counts),
                               'in_progress_or_interrupted': incomplete}
    if len({r['instance_id'] for r in admitted}) != len(admitted): raise ValueError('Duplicate task admission')
    report = {'at_utc': datetime.now(timezone.utc).isoformat(),
              'state': 'CONTROL_POOL_READY' if 200 <= len(admitted) <= 300 and not failures else 'POOL_SHORTFALL_OR_REVIEW',
              'qualified_tasks': len(admitted), 'target': [200, 300], 'sources': totals,
              'audit_failures': failures, 'qualified_by_repository': dict(Counter(r['repo'] for r in admitted)),
              'admitted_metadata': admitted, 'generation_ready': False,
              'generation_remaining': 'Collector integration, full reserve freeze, deploy-bundle decision and cost reconciliation.'}
    name = 'control-audit-' + datetime.now(timezone.utc).strftime('%H%M%S') + '.json'
    (OUT / name).write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ['state', 'qualified_tasks', 'qualified_by_repository', 'audit_failures']}))
    print('Receipt:', name)


if __name__ == '__main__': main()
