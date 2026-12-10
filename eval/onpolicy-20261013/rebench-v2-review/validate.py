"""Bounded, resumable CPU validation; failed attempts are never overwritten or retried."""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from metadata_env import prepare as prepare_metadata_env
from catalog import metadata as catalog_metadata
from base_build_artifacts import prepare as prepare_base_build_artifacts

HERE = Path(__file__).resolve().parent
WORK = Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
EVIDENCE = HERE / 'validation'


def git(*args, cwd):
    return subprocess.check_output(['git',*args],cwd=cwd,stderr=subprocess.STDOUT,text=True).strip()


def snapshot(meta):
    target = HERE/'snapshots'/f"{meta['instance_id']}.tgz"
    if target.exists():
        meta['snapshot_sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
        return target
    target.parent.mkdir(exist_ok=True)
    prefix = meta['instance_id'].rsplit('_',1)[0]
    with tempfile.TemporaryDirectory(prefix='snapshot-',dir=WORK) as tmp:
        src = Path(tmp)
        git('init','-b','main',cwd=src)
        git('fetch','--no-tags',str(WORK/'repos'/f'{prefix}.git'),meta['base_commit'],cwd=src)
        git('checkout','-B','main','FETCH_HEAD',cwd=src)
        git('config','user.name','Heldout snapshot builder',cwd=src)
        git('config','user.email','heldout@localhost',cwd=src)
        assert git('rev-parse','HEAD',cwd=src) == meta['base_commit']
        assert not git('status','--porcelain',cwd=src)
        assert git('rev-parse','--is-shallow-repository',cwd=src) == 'false'
        # Only base_commit and ancestors are fetched; no later branch/tag or gold commit.
        refs = git('show-ref',cwd=src).splitlines()
        assert all(line.startswith(meta['base_commit']+' ') for line in refs)
        git('gc','--prune=now',cwd=src)
        meta['snapshot_commit_count'] = int(git('rev-list','--count','HEAD',cwd=src))
        generated = prepare_base_build_artifacts(meta, src)
        if generated:
            # Archive tracked base files, its Git history and the exact ignored version module only.
            members=['./.git']+['./'+p for p in git('ls-files',cwd=src).splitlines()]+['./'+p for p in generated]
            subprocess.run(['tar','-czf',str(target),'-C',str(src),'--no-recursion','.',
                            '--recursion','--null','-T','-'],
                           input=('\0'.join(members)+'\0').encode(),check=True)
        else:
            subprocess.run(['tar','-czf',str(target),'-C',str(src),'.'],check=True)
    meta['snapshot_sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
    return target


def grade(meta, arm, repetition):
    iid = meta['instance_id']
    dest = EVIDENCE/iid/f'{arm}-{repetition}'
    if (dest/'result.json').exists():
        return json.loads((dest/'result.json').read_text())
    if dest.exists():
        return dict(resolved=False,test_exit_code=-1,error_message='Previous incomplete attempt; not retried',wall_seconds=0)
    dest.parent.mkdir(parents=True,exist_ok=True)
    python = prepare_metadata_env(iid)
    # New network namespace proves tests cannot depend on downloads or online services.
    cmd = ['unshare','-Urn',str(python),str(HERE/'grade_one.py'),iid,arm,str(dest)]
    start = time.monotonic()
    with (dest.parent/f'{arm}-{repetition}.console.log').open('x') as log:
        proc = subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,
                                env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OTEL_SDK_DISABLED':'true',
                                     'LITELLM_LOCAL_MODEL_COST_MAP':'true','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
        try:
            proc.wait(timeout=300)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
    if (dest/'result.json').exists():
        data=json.loads((dest/'result.json').read_text())
    else:
        data=dict(resolved=False,test_exit_code=-1,error_message=f'grader process exited {proc.returncode}',wall_seconds=time.monotonic()-start)
    data['process_wall_seconds']=round(time.monotonic()-start,4)
    data['artifact']=str(dest.relative_to(HERE))
    return data


def qualifies(result, arm):
    tests=[c for c in result.get('commands',[]) if ' -m pytest ' in c['command']]
    if len(tests)!=1 or result.get('process_wall_seconds',result.get('wall_seconds',999)) >= 300:
        return False
    test=tests[0]
    if arm=='gold':
        return result.get('resolved') is True and result['test_exit_code']==0 and test.get('tests',0)>0
    return (result.get('resolved') is False and result['test_exit_code']==1 and
            test.get('failures',0)>0 and test.get('errors',0)==0 and not result.get('error_message'))


def main():
    global EVIDENCE
    ap=argparse.ArgumentParser()
    ap.add_argument('--repo',required=True)
    ap.add_argument('--limit',type=int,default=20)
    ap.add_argument('--ids',nargs='*')
    ap.add_argument('--max-attempts',type=int,default=0)
    ap.add_argument('--evidence',default='validation')
    args=ap.parse_args()
    EVIDENCE = (HERE / args.evidence).resolve()
    assert EVIDENCE.is_relative_to(HERE)
    metadata=catalog_metadata()
    selected=[m for m in metadata if m['instance_id'].startswith(args.repo+'_') and not m['prefilter_reasons']]
    if args.ids:
        selected=[m for m in selected if m['instance_id'] in args.ids]
    selected.sort(key=lambda m:(m['created_at'],m['instance_id']),reverse=True)
    kept=0
    attempted=0
    for m in selected:
        receipt=EVIDENCE/m['instance_id']/'summary.json'
        if receipt.exists():
            previous=json.loads(receipt.read_text())
            kept+=previous['status']=='kept'
            if kept>=args.limit:
                break
            continue
        print('Validating',m['instance_id'],m['version'],flush=True)
        attempted+=1
        try:
            snapshot(m)
            for arm,repeat in [('gold',1),('empty',1),('gold',2),('empty',2)]:
                r=grade(m,arm,repeat)
                m['validations'].append(dict(arm=arm,repetition=repeat,**{k:v for k,v in r.items() if k not in ['arm','commands','test_output','trace']}))
                if not qualifies(r,arm):
                    m['reason']=f'{arm}_validation_failed'
                    tests = [c for c in r.get('commands', []) if ' -m pytest ' in c['command']]
                    if not tests or any(c.get('tests') is None or c.get('errors', 0) > 0 for c in tests):
                        m['reason'] = 'infrastructure_error'
                        if arm == 'empty' and r.get('test_exit_code') in (1, 2):
                            m['reason'] = 'empty_nonassertion_rejected'
                    break
            else:
                m['status']='kept'
                m['reason']='gold_passes_twice_empty_fails_twice_offline'
                kept+=1
        except Exception as exc:
            m['reason']='infrastructure_error'
            m['error']=repr(exc)
        receipt.parent.mkdir(parents=True,exist_ok=True)
        receipt.write_text(json.dumps(m,indent=2)+'\n')
        print(m['instance_id'],m['status'],m['reason'],'kept',kept,flush=True)
        if kept>=args.limit:
            break
        if args.max_attempts and attempted>=args.max_attempts:
            break
        if m['reason'] != 'empty_nonassertion_rejected' and (m['reason']=='infrastructure_error' or (m['validations'] and m['validations'][-1].get('test_exit_code') in (-1, 2, 3, 4, 5))):
            print('Infrastructure/collection failure: stopping this repository for diagnosis.',flush=True)
            break


if __name__=='__main__':
    main()
