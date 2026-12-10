"""Replay seven frozen, already exposed training traces on CPU.

No model is called. The verifier consumes task specifications opaquely and only
verdict metadata is returned. A mismatched reconstruction earns no victory lap.
"""
from __future__ import annotations
import asyncio
from concurrent.futures import ThreadPoolExecutor
import dataclasses
from datetime import datetime, timezone
import hashlib
import importlib.metadata as md
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
POOL = ROOT/'eval/lora-rft-20261016/pool'

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text())
def save(p, value):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, default=str)
        f.write('\n')

def observe(step):
    value = step.get('observation', {}).get('content', '')
    try: return json.loads(value) if isinstance(value, str) else value
    except ValueError: return {}

def task_data(iid):
    for line in (POOL/'tasks.jsonl').read_bytes().splitlines():
        hit = re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"', line)
        if hit and hit[1].decode() == iid:
            row = json.loads(line)
            row['patch'] = ''  # Reference patch never participates in replay.
            return row, hashlib.sha256(line).hexdigest()
    raise KeyError(iid)

def freeze():
    preflight = read(OUT/'replay-preflight-v2.json')
    details = read(OUT/'rejected-edit-details.json')
    rows = []
    for r in preflight['rows']:
        assert r['state'] == 'MATCHED_LOCK'
        d = next(x for x in details if (x['task'], x['arm']) == (r['task'], r['arm']))
        tp = ROOT/Path(d['trace_path'].replace('\\','/'))
        assert sha(tp) == r['trace_sha256']
        assert sha(POOL/'snapshots'/f"{r['task']}.tgz") == r['snapshot_expected']
        tr = read(tp)
        # The final saved patch must still describe the cutoff source state.
        for s in tr['steps']:
            if s.get('source') != 'agent' or s['step_id'] < r['first_denied_step']: continue
            for c in s.get('tool_calls', []):
                if c['function_name'] in ('edit_file','write_file','run_command'):
                    assert observe(s).get('error_type') == 'BudgetExceeded', (r['task'], s['step_id'])
        sp = ROOT/f"eval/lora-rft-20261020-v2gen/gen-{r['arm']}/evidence/working/generation/summary.json"
        recorded = next(x for x in read(sp)['runs'] if x['task']==r['task'] and x['bundle']==f"v2-{r['arm']}")
        target = OUT/'replay'/f"{r['task']}-{r['arm']}"
        target.mkdir(parents=True, exist_ok=False)
        (target/'recorded-agent.patch').write_text(recorded['patch'], encoding='utf-8', newline='')
        _, task_hash = task_data(r['task'])
        rows.append({**r, 'trace_path': str(tp), 'summary_sha256': sha(sp),
                     'task_row_sha256': task_hash, 'recorded_patch_sha256': sha(target/'recorded-agent.patch')})
    plan = {'at_utc':datetime.now(timezone.utc).isoformat(), 'state':'FROZEN_CPU_REPLAY',
            'selection':preflight['selection'], 'rows':rows, 'script_sha256':sha(__file__),
            'preflight_sha256':sha(OUT/'replay-preflight-v2.json'),
            'eligibility_sha256':sha(OUT/'training-audit-eligibility.json'),
            'network':'unshare -Urn', 'max_parallel':2, 'per_case_seconds':900,
            'attempts_per_case':1, 'model_calls':0, 'gpu':False,
            'grading_order':['reconstructed_cutoff','first_denied_mutation'],
            'limits':['No raw token stream or original full filesystem checkpoint exists.',
                      'Recorded actions rebuild the source state; exact recorded submitted patch equality is mandatory.',
                      'Local matching dependency versions are not a claim of identical hardware or latency.',
                      'Original generation had 768 seconds, not the competition eight-minute cap.',
                      'A diagnostic rescue is not a prediction of live 30-call behavior.']}
    save(OUT/'replay-plan.json', plan)
    print(json.dumps({'state':plan['state'],'cases':len(rows),'model_calls':0}))

async def worker(iid, arm):
    os.environ.update(CUDA_VISIBLE_DEVICES='', OTEL_SDK_DISABLED='true',
                      LITELLM_LOCAL_MODEL_COST_MAP='true', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    plan = read(OUT/'replay-plan.json')
    assert sha(__file__) == plan['script_sha256']
    row = next(r for r in plan['rows'] if (r['task'],r['arm']) == (iid,arm))
    dest = OUT/'replay'/f'{iid}-{arm}'
    save(dest/'started.json', {'at_utc':datetime.now(timezone.utc).isoformat()})
    logging.basicConfig(filename=dest/'private-runtime.log', level=logging.WARNING)
    result = {'task':iid, 'arm':arm, 'original_resolved':row['original_resolved'],
              'state':'RECONSTRUCTION_NOT_VERIFIED', 'model_calls':0, 'steps':[]}
    begin = time.perf_counter()
    manager = None
    try:
        from adk_submission import ModelRegistry
        from swegemma.config import EvalConfig
        from swegemma.models import Task
        from swegemma.context import SwegemmaContext
        from swegemma.budget import EvaluationBudget, HarnessLimits
        from swegemma.sandbox.subprocess import SubprocessManager
        from swegemma.harness import container_setup as setup
        from swegemma.harness.verification import verify_task
        from swegemma.tools import workspace, execution
        from swegemma.tools import base
        assert sha(base.__file__) == '535a0e6d121549b41906685d0e440e8709c4b8b434bc31dcc82fa7740ec66281'
        result['packages'] = {k:md.version(k) for k in ['swegemma','adk-submission','adk-eval-core','google-adk','litellm']}
        result['runtime_sources'] = {m.__name__:sha(m.__file__) for m in [base,workspace,execution,setup]}
        td, task_hash = task_data(iid)
        assert task_hash == row['task_row_sha256']
        task = Task(**{k:v for k,v in td.items() if k in {f.name for f in dataclasses.fields(Task)}})
        snapshot = POOL/'snapshots'/f'{iid}.tgz'
        assert sha(snapshot) == row['snapshot_expected']
        trace_path = Path(row['trace_path'])
        assert sha(trace_path) == row['trace_sha256']
        trace = read(trace_path)
        cfg = EvalConfig(tasks_path=POOL/'tasks.jsonl', snapshots_dir=POOL/'snapshots',
                         results_dir=dest, submission_dir=dest, models=ModelRegistry(),
                         sandbox='subprocess', timeout_seconds=120, wheels_dir=None)
        manager = SubprocessManager(base_dir=Path('/tmp/gemma-rejected-replay-20261022')/f'{iid}-{arm}', timeout_seconds=120)
        sid = manager.start()
        setup.setup_container_wheels(manager,sid,cfg)
        setup.extract_snapshot(manager,sid,snapshot)
        setup.setup_git_exclude(manager,sid)
        setup.install_editable_package(manager,sid)
        setup.install_test_dependencies(manager,sid,task.repo,config=cfg)
        setup.setup_workspace_test_config(manager,sid,repo=task.repo)
        setup.setup_baseline_commit(manager,sid,'baseline')
        ctx = SwegemmaContext(docker_manager=manager,container_id=sid,task=task,
                              budget=EvaluationBudget(time_minutes=None,tool_calls=None),
                              harness=HarnessLimits(command_timeout_seconds=120,max_stdout_chars=5000))
        funcs = {n:getattr(workspace,n) for n in ['read_file','edit_file','write_file']}
        funcs.update({n:getattr(execution,n) for n in ['run_command','submit_patch','get_status']})
        for step in trace['steps']:
            if step.get('source')!='agent' or step['step_id']>=row['first_denied_step']:continue
            original=observe(step)
            for call in step.get('tool_calls',[]):
                name=call['function_name']
                if name=='get_status':continue  # No filesystem effect; generation is not rerun.
                if original.get('error_type')=='BudgetExceeded':continue
                assert name in funcs,name
                started=time.perf_counter()
                try: actual=json.loads(funcs[name](ctx,**call['arguments']))
                except TypeError: actual={'status':'error','error_type':'ArgumentBindingError'}
                item={'step':step['step_id'],'tool':name,'expected_status':original.get('status'),
                      'actual_status':actual.get('status'),'expected_error':original.get('error_type'),
                      'actual_error':actual.get('error_type'),'seconds':time.perf_counter()-started}
                result['steps'].append(item)
                if name in ('edit_file','write_file') and original.get('status')=='ok':
                    assert actual.get('status')=='ok', f'Historical mutation did not reproduce at step {step["step_id"]}'
        execution.submit_patch(ctx)
        before=ctx.submitted_patch
        (dest/'reconstructed-cutoff.patch').write_text(before, encoding='utf-8', newline='')
        assert sha(dest/'recorded-agent.patch') == row['recorded_patch_sha256']
        result['recorded_patch_equal'] = before == (dest/'recorded-agent.patch').read_text()
        assert result['recorded_patch_equal'], 'Recorded source patch differs; no guessed undo or repair'
        target=next(s for s in trace['steps'] if s['step_id']==row['first_denied_step'])
        assert len(target['tool_calls'])==1
        call=target['tool_calls'][0]
        assert call['function_name']=='edit_file'
        t=time.perf_counter()
        mutation=json.loads(workspace.edit_file(ctx,**call['arguments']))
        result['mutation']={k:v for k,v in mutation.items() if k!='diff'}
        result['mutation_seconds']=time.perf_counter()-t
        if mutation.get('status')!='ok':
            result['state']='DENIED_EDIT_WOULD_FAIL'
            return
        execution.submit_patch(ctx)
        after=ctx.submitted_patch
        (dest/'counterfactual.patch').write_text(after, encoding='utf-8', newline='')
        result['patch_changed']=after!=before
        if after==before:
            result['state']='DENIED_EDIT_NO_PATCH_CHANGE'
            return
        manager.stop(sid)
        result['verdicts']=[]
        for label,patch in [('reconstructed_cutoff',before),('first_denied_mutation',after)]:
            grade_dir=dest/label
            grade_dir.mkdir(exist_ok=False)
            grader=SubprocessManager(base_dir=Path('/tmp/gemma-rejected-grade-20261022')/f'{iid}-{arm}-{label}',timeout_seconds=120)
            t=time.perf_counter()
            got=await verify_task(grader,cfg,task,snapshot,agent_patch=patch,start_time=t)
            verdict={'label':label,'resolved':got.resolved,'test_exit_code':got.test_exit_code,
                     'has_error':bool(got.error),'seconds':time.perf_counter()-t,
                     'test_output_sha256':hashlib.sha256(got.test_output.encode()).hexdigest()}
            save(grade_dir/'verdict.json',verdict)
            result['verdicts'].append(verdict)
        result['state']='CPU_REPLAY_COMPLETE'
    except Exception as exc:
        result['error_type']=type(exc).__name__
        result['error']=str(exc)[:500]
        logging.exception('Replay stopped; evidence does not improve by wishful editing.')
    finally:
        if manager is not None: manager.cleanup_all()
        result['seconds']=time.perf_counter()-begin
        save(dest/'result.json',result)
        print(json.dumps({k:v for k,v in result.items() if k not in ('steps','runtime_sources','packages')}),flush=True)

def launch():
    plan=read(OUT/'replay-plan.json')
    assert sha(__file__)==plan['script_sha256']
    save(OUT/'replay-launch.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'plan_sha256':sha(OUT/'replay-plan.json')})
    def one(row):
        dest=OUT/'replay'/f"{row['task']}-{row['arm']}"
        cmd=['unshare','-Urn',row['python'],str(Path(__file__).resolve()),'worker',row['task'],row['arm']]
        try:
            with (dest/'private-console.log').open('x') as log:
                done=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=900)
            state={'task':row['task'],'arm':row['arm'],'process_exit':done.returncode}
        except subprocess.TimeoutExpired:
            state={'task':row['task'],'arm':row['arm'],'state':'PROCESS_TIMEOUT'}
        save(dest/'process.json',state)
        result=read(dest/'result.json') if (dest/'result.json').exists() else state
        print(json.dumps({k:result.get(k) for k in ['task','arm','state','recorded_patch_equal','mutation','verdicts','error','seconds']}),flush=True)
        return result
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(one,plan['rows']))
    save(OUT/'replay-results.json',{'plan_sha256':sha(OUT/'replay-plan.json'),'rows':results,'model_calls':0})

if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='launch':launch()
    else:asyncio.run(worker(sys.argv[2],sys.argv[3]))
