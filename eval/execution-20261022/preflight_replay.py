"""Read-only Linux environment preflight; the butler checks the keys first."""
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CASES = [('click_2397', 'a'), ('narwhals_2106', 'a'), ('wtforms_592', 'a'),
         ('cfn-lint_3947', 'b'), ('pystac_984', 'b'),
         ('werkzeug_2692', 'a'), ('cfn-lint_4023', 'b')]

def main():
    details = json.loads((OUT/'rejected-edit-details.json').read_text())
    pool = ROOT/'eval/lora-rft-20261016/pool'
    manifest = json.loads((pool/'pool-manifest.json').read_text())
    overrides = json.loads((pool/'env/task-environments.json').read_text())
    roots = [Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs'),
             Path('/home/raydestar/gemma4-onpolicy-20261013/envs')]
    rows = []
    for task, arm in CASES:
        source = next(r for r in details if (r['task'], r['arm']) == (task, arm))
        assert source['denied'][0]['step_id'] == source['first_denied_mutation']['step_id']
        env_name = overrides.get(task, task.split('_')[0])
        lock = pool/'env'/env_name/'requirements.lock'
        matches = [r/task/'bin/python' for r in roots if (r/task/'bin/python').exists()]
        if not matches:
            matches = [r/env_name/'bin/python' for r in roots if (r/env_name/'bin/python').exists()]
        row = {'task': task, 'arm': arm, 'original_resolved': source['resolved'],
               'trace_sha256': source['trace_sha256'], 'environment': env_name,
               'requirements_sha256': hashlib.sha256(lock.read_bytes()).hexdigest(),
               'snapshot_expected': manifest['files'][f'snapshots/{task}.tgz']['sha256'],
               'first_denied_step': source['first_denied_mutation']['step_id'],
               'original_elapsed_s': source['first_denied_mutation']['elapsed_s'],
               'original_remaining_s': 768-source['first_denied_mutation']['elapsed_s']}
        if not matches:
            row['state'] = 'NO_EXISTING_ENVIRONMENT'
        else:
            python = matches[0]
            # The first distribution wins on sys.path; inherited duplicates must
            # not overwrite the package that Python actually selects.
            code = "import importlib.metadata as m,json,sys;names={d.metadata['Name'].lower().replace('_','-') for d in m.distributions()};print(json.dumps({'python':sys.version,'packages':{n:m.version(n) for n in names}}))"
            result = subprocess.run([str(python), '-c', code], capture_output=True, text=True)
            if result.returncode:
                row['state'] = 'ENVIRONMENT_READ_ERROR'
            else:
                identity = json.loads(result.stdout)
                required = dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)', lock.read_text(), re.M))
                mismatch = {k: {'required': v, 'actual': identity['packages'].get(k.lower().replace('_','-'))}
                            for k,v in required.items() if identity['packages'].get(k.lower().replace('_','-')) != v}
                row.update(python=str(python), identity=identity, dependency_mismatches=mismatch,
                           state='MATCHED_LOCK' if not mismatch else 'LOCK_MISMATCH')
        rows.append(row)
    result = {'selection': 'First five read-only-shell candidate failures in audit order, max one per repository, plus both first-denial solved controls; frozen before replay outcomes.',
              'model_calls': 0, 'gpu': False, 'rows': rows}
    (OUT/'replay-preflight-v2.json').write_text(json.dumps(result, indent=2))
    print(json.dumps([{k:v for k,v in r.items() if k not in ('identity','snapshot_expected','trace_sha256')} for r in rows], indent=2))

if __name__ == '__main__': main()
