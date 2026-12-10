"""Apply each model proposal once and grade in isolated CPU-only task environments."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import dataclasses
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

OUT=Path(__file__).resolve().parent/'fence-audit'
ROOT=OUT.parents[3]
POOL=ROOT/'eval/lora-rft-20261016/pool'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text())
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,default=str)

def task_data(iid):
    for line in (POOL/'tasks.jsonl').read_bytes().splitlines():
        hit=re.search(rb'"instance_id"\s*:\s*"([^"\\]+)"',line)
        if hit and hit[1].decode()==iid:
            d=json.loads(line); d['patch']=''
            return d,hashlib.sha256(line).hexdigest()
    raise KeyError(iid)

async def worker(iid,arm):
    os.environ.update(CUDA_VISIBLE_DEVICES='',OTEL_SDK_DISABLED='true',LITELLM_LOCAL_MODEL_COST_MAP='true',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    plan=read(OUT/'plan.json'); bind=read(OUT/'grade-binding.json')
    assert sha(__file__)==bind['script_sha256']
    assert sha(OUT/'generation-results.json')==bind['responses_sha256']
    row=next(x for x in plan['rows'] if x['task']==iid)
    response=next(x for x in read(OUT/'generation-results.json')['rows'] if (x['task'],x['arm'])==(iid,arm))
    dest=OUT/'grades'/f'{iid}-{arm}';dest.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(filename=dest/'private-runtime.log',level=logging.WARNING)
    result={'task':iid,'arm':arm,'state':'NOT_GRADED','historically_resolved':row['historically_resolved']}
    t=time.perf_counter();manager=None
    try:
        if response['state']!='GENERATED':result['state']='INFERENCE_ERROR';return
        try:
            proposal=json.loads(response['response'].strip())
            edits=proposal['edits']
            assert isinstance(edits,list) and len(edits)<=6
            for e in edits:
                assert set(e)=={'filepath','old_string','new_string'}
                assert e['filepath'] in row['paths']
                assert all(isinstance(e[k],str) for k in e) and e['old_string']
        except Exception as exc:
            result.update(state='INVALID_PROPOSAL',error_type=type(exc).__name__);return
        result['json_valid']=True;result['proposed_edits']=len(edits)
        required=dict(re.findall(r'^([A-Za-z0-9_.-]+)==([^\s]+)',(POOL/'env'/row['environment']/'requirements.lock').read_text(),re.M))
        assert sha(POOL/'env'/row['environment']/'requirements.lock')==row['requirements_sha256']
        mismatch={k:(v,md.version(k)) for k,v in required.items() if md.version(k)!=v}
        assert not mismatch,repr(mismatch)
        from adk_submission import ModelRegistry
        from swegemma.config import EvalConfig
        from swegemma.models import Task
        from swegemma.context import SwegemmaContext
        from swegemma.budget import EvaluationBudget,HarnessLimits
        from swegemma.sandbox.subprocess import SubprocessManager
        from swegemma.harness import container_setup as setup
        from swegemma.harness.verification import verify_task
        from swegemma.tools import workspace,execution,base
        assert sha(base.__file__)=='535a0e6d121549b41906685d0e440e8709c4b8b434bc31dcc82fa7740ec66281'
        result['packages']={k:md.version(k) for k in ['swegemma','adk-submission','adk-eval-core','google-adk','litellm']}
        td,th=task_data(iid);assert th==row['task_row_sha256']
        task=Task(**{k:v for k,v in td.items() if k in {f.name for f in dataclasses.fields(Task)}})
        snapshot=POOL/'snapshots'/f'{iid}.tgz';assert sha(snapshot)==row['snapshot_sha256']
        cfg=EvalConfig(tasks_path=POOL/'tasks.jsonl',snapshots_dir=POOL/'snapshots',results_dir=dest,submission_dir=dest,models=ModelRegistry(),sandbox='subprocess',timeout_seconds=240,wheels_dir=None)
        manager=SubprocessManager(base_dir=Path('/tmp/gemma-context-pair-20261022')/f'{iid}-{arm}',timeout_seconds=240)
        sid=manager.start()
        setup.setup_container_wheels(manager,sid,cfg)
        setup.extract_snapshot(manager,sid,snapshot)
        setup.setup_git_exclude(manager,sid)
        setup.install_editable_package(manager,sid)
        setup.install_test_dependencies(manager,sid,task.repo,config=cfg)
        setup.setup_workspace_test_config(manager,sid,repo=task.repo)
        setup.setup_baseline_commit(manager,sid,'baseline')
        ctx=SwegemmaContext(docker_manager=manager,container_id=sid,task=task,budget=EvaluationBudget(time_minutes=None,tool_calls=None),harness=HarnessLimits(command_timeout_seconds=240,max_stdout_chars=5000))
        result['mutations']=[]
        for e in edits:
            mutation=json.loads(workspace.edit_file(ctx,**e))
            result['mutations'].append({k:v for k,v in mutation.items() if k!='diff'})
            if mutation.get('status')!='ok':result['state']='EDIT_REJECTED';return
        result['edits_applied']=True
        execution.submit_patch(ctx);patch=ctx.submitted_patch
        (dest/'agent.patch').write_text(patch,encoding='utf-8',newline='')
        result['patch_sha256']=sha(dest/'agent.patch');result['patch_nonempty']=bool(patch)
        manager.stop(sid)
        grader=SubprocessManager(base_dir=Path('/tmp/gemma-context-grade-20261022')/f'{iid}-{arm}',timeout_seconds=240)
        v=await verify_task(grader,cfg,task,snapshot,agent_patch=patch,start_time=time.perf_counter())
        result['verdict']={'resolved':v.resolved,'test_exit_code':v.test_exit_code,'has_error':bool(v.error),
                           'test_output_sha256':hashlib.sha256(v.test_output.encode()).hexdigest(),
                           'summary_counts':re.findall(r'\b\d+ (?:passed|failed|errors?|skipped|deselected|xfailed|xpassed)\b',v.test_output)[-14:],
                           'collection_error':bool(re.search(r'ERROR collecting|errors? during collection|no tests ran',v.test_output,re.I))}
        result['state']='VERIFIER_ERROR' if v.error or v.test_exit_code not in (0,1) or result['verdict']['collection_error'] else ('PASS' if v.resolved else 'FAIL')
    except Exception as exc:
        result.update(state='INFRASTRUCTURE_ERROR',error_type=type(exc).__name__,error=str(exc)[:500])
        logging.exception('The evidence remains on the tray, even when the experiment does not.')
    finally:
        if manager is not None:manager.cleanup_all()
        result['seconds']=time.perf_counter()-t
        save(dest/'result.json',result)
        print(json.dumps({k:result[k] for k in ['task','arm','state','seconds']}),flush=True)

def launch():
    plan=read(OUT/'plan.json')
    save(OUT/'grade-binding.json',{'script_sha256':sha(__file__),'responses_sha256':sha(OUT/'generation-results.json'),'plan_sha256':sha(OUT/'plan.json'),'network':'unshare -Urn','max_parallel':2,'attempts_per_arm':1})
    def one(s):
        row=next(r for r in plan['rows'] if r['task']==s['task'])
        logs=OUT/'grade-processes';logs.mkdir(exist_ok=True)
        with (logs/f"{s['task']}-{s['arm']}.log").open('x') as f:
            done=subprocess.run(['unshare','-Urn',row['python'],str(Path(__file__).resolve()),'worker',s['task'],s['arm']],stdout=f,stderr=subprocess.STDOUT,timeout=700)
        result_path=OUT/'grades'/f"{s['task']}-{s['arm']}"/'result.json'
        result=read(result_path) if result_path.exists() else {**s,'state':'PROCESS_ERROR','exit':done.returncode}
        print(json.dumps({k:v for k,v in result.items() if k not in ['mutations','packages']}),flush=True)
        return result
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(one,plan['schedule']))
    save(OUT/'grade-results.json',{'rows':results,'model_calls':0,'gpu':False})

if __name__=='__main__':
    if sys.argv[1]=='launch':launch()
    else:asyncio.run(worker(sys.argv[2],sys.argv[3]))
