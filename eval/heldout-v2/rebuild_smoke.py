"""Reconstruct pinned environments without grading tasks or invoking a model."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-heldout-v2-rebuild-20261012')
EVIDENCE = HERE / 'rebuild-check-20261012'


def main():
    if WORK.exists() or EVIDENCE.exists():
        raise SystemExit('Existing reconstruction preserved; choose a new dated destination.')
    WORK.mkdir()
    EVIDENCE.mkdir()
    manifest = json.loads((HERE / 'manifest.json').read_text())
    routes = json.loads((HERE / 'routing.json').read_text())
    identities = json.loads((HERE / 'env/runtime-identities.json').read_text())
    assert manifest['status'] == 'validated'
    chosen = {}
    for iid in sorted(routes):
        chosen.setdefault(iid.rsplit('_', 1)[0], iid)
    plan = {'created_utc': datetime.now(timezone.utc).isoformat(), 'samples': chosen,
            'scope': 'Rebuild base plus every released repository environment; one base-metadata environment per repository. Imports and identities only, no task grading or model calls.'}
    (EVIDENCE / 'plan.json').write_text(json.dumps(plan, indent=2))
    env = {**os.environ, 'HELDOUT_BASE_HARNESS': str(WORK / 'base')}
    with (EVIDENCE / 'base.log').open('x') as log:
        subprocess.run(['bash', str(HERE / 'rebuild_base.sh'), str(WORK / 'base')],
                       env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=900)
    import metadata_env
    metadata_env.WORK = WORK
    metadata_env.BASE = WORK / 'base'
    results = []
    for name, iid in chosen.items():
        result = {'repo_prefix': name, 'instance_id': iid}
        try:
            parent = WORK / 'envs' / name
            with (EVIDENCE / f'{name}.log').open('x') as log:
                subprocess.run(['bash', str(HERE / 'env' / name / 'rebuild.sh'), str(parent)],
                               env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
            (parent / 'ready.json').write_text(json.dumps({'source': 'pinned release reconstruction'}))
            python = metadata_env.prepare(iid)
            imports = subprocess.run([str(python), '-c',
                                      'import google.adk, swegemma.evaluate, litellm'],
                                     capture_output=True, text=True, timeout=90)
            (EVIDENCE / f'{name}-imports.log').write_text(imports.stdout + imports.stderr)
            imports.check_returncode()
            actual = json.loads(subprocess.check_output(
                [str(python), str(HERE / 'check_runtime.py'), '--print'], text=True))
            expected = identities[routes[iid]['python']]
            (EVIDENCE / f'{name}-identity.json').write_text(json.dumps(actual, indent=2))
            assert actual == expected, 'Reconstructed runtime identity differs from validated runtime'
            result['status'] = 'PASS'
        except Exception as exc:
            result.update(status='FAIL', error=repr(exc))
        results.append(result)
        with (EVIDENCE / 'outcomes.jsonl').open('a') as log:
            log.write(json.dumps(result) + '\n')
        print(name, result['status'], flush=True)
    status = 'PASS' if all(row['status'] == 'PASS' for row in results) else 'FAIL'
    (EVIDENCE / 'summary.json').write_text(json.dumps(
        {'status': status, 'repositories': len(results), 'results': results}, indent=2))
    print(f'Reconstruction {status}: {len(results)} repository environments. The seals have been checked, not merely admired.')
    return 0 if status == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
