"""Admit the exact replacement build only after the complete frozen CPU comparison."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'dev/loop'))
from run_local import wsl_path

plan = json.loads((HERE/'control-plan.json').read_text())
rows = []
for iid in plan['task_ids']:
    for arm in plan['arms']:
        pair = []
        for host in plan['harnesses']:
            path = HERE/'controls-isolated'/host/iid/arm/'result.json'
            result = json.loads(path.read_text())
            assert result.get('error') is None, (host,iid,arm,'harness error')
            assert result.get('total_llm_calls',0) == 0
            expected_exit = 0 if arm=='gold' else (124 if iid=='rich_4006' else 1)
            assert (result['resolved'],result['test_exit_code']) == (arm=='gold',expected_exit), (host,iid,arm)
            outcome = 'PASS' if arm=='gold' else ('TEST_TIMEOUT' if expected_exit==124 else 'ASSERTION_FAIL')
            pair.append((result['resolved'],result['test_exit_code']))
            rows.append({'task':iid,'arm':arm,'harness':host,'outcome':outcome,
                         'wall_seconds':result['wall_seconds'],'result':str(path.relative_to(ROOT)),
                         'result_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        assert pair[0] == pair[1]
verify = json.loads((HERE/'import-wheel-verification.json').read_text())
assert verify['status']=='PASS' and len(verify['installed_wheels'])==8
old = json.loads((HERE/'old-runtime-identity.json').read_text(encoding='utf-8-sig'))
current = json.loads(subprocess.check_output(['wsl.exe','-d','Ubuntu-22.04','--exec',old['executable'],
                    wsl_path(ROOT/'dev/loop/runtime_identity.py')],text=True))
assert old['packages']==current['packages'] and old['core_installed_files']==current['core_installed_files']
report = {'status':'PASS','matched_pairs':8,'distinct_tasks':4,'repositories':2,'grading_runs':16,
          'initial_attempts_preserved':'controls/ and cache-isolation-correction.json',
          'old_environment_unchanged':True,'model_calls':0,'gpu_used':False,'rows':rows,
          'caveat':'rich_4006 empty patch times out in pytest on both harnesses; this is separate from an assertion failure. Local sandbox remains Python 3.13 Docker, not hosted Python 3.12 subprocess.'}
with (HERE/'control-comparison.json').open('x') as f:
    json.dump(report,f,indent=2)
print('PASS: eight paired verdicts across four tasks, with the test timeout kept explicit. No gilding the denominator.')
