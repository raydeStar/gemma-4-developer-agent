"""One owner-directed GPU queue: restored baseline, then structural sanity screen.

Run only after reviewed CPU controls pass. All attempts are preserved; no retries.
"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from google.colab import runtime

LABEL='screen4-swing20-v2-notes-vs-v2-think2048-vs-ext-budgetaware-v2-rep-vs-ext-budgetaware-v2'
BENCH_DATASET='raydestar/gemma-day-20261014'
HELDOUT_DATASET='raydestar/gemma-heldout'
WITH_ADAPTERS=False
CONFIG_OVERRIDE=None
MARK=Path('/content/structural-attempt.json')
assert not MARK.exists(), 'Existing attempt: preserve it; do not rerun this cell.'
START=time.monotonic()
MARK.write_text(json.dumps({'label':LABEL,'started':time.time()}))
UP=Path('/content/structural-evidence')
DEST=UP/LABEL
DEST.mkdir(parents=True,exist_ok=False)


def release_cap():
    time.sleep(530*60)
    print('Hard allocation cap: releasing runtime. The meter may rest.',flush=True)
    runtime.unassign()


def capture():
    working=Path('/content/working')
    if working.exists():
        shutil.copytree(working,DEST/'working',dirs_exist_ok=True)
    shutil.copy2(MARK,DEST/MARK.name)
    for p in Path('/content').glob('structural-*.log'):
        shutil.copy2(p,DEST/p.name)
    (UP/'dataset-metadata.json').write_text(json.dumps({'title':'gemma-colab-bench',
        'id':'raydestar/gemma-colab-bench','isPrivate':True,'licenses':[{'name':'other'}]}))
    shutil.make_archive('/content/structural-evidence','zip',DEST)
    response=subprocess.run(['kaggle','datasets','version','-p',str(UP),'--dir-mode','zip','-m',LABEL],
        capture_output=True,text=True,timeout=180)
    print('EVIDENCE_UPLOAD',response.returncode,response.stdout[-1500:],response.stderr[-500:],flush=True)
    if response.returncode:
        raise RuntimeError('Evidence upload failed; local structural-evidence.zip preserved until runtime release')


def read_progress(directory):
    observed={}
    for p in [directory/'summary.json',*directory.glob('groups/*/summary.json')]:
        try:
            for row in json.loads(p.read_text()).get('runs',[]):
                observed[(row['task'],row['bundle'])]=row
        except (FileNotFoundError,json.JSONDecodeError):
            pass
    return list(observed.values())


threading.Thread(target=release_cap,daemon=True).start()
try:
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],text=True).strip()
    assert 'A100' in gpu and len(gpu.splitlines())==1, f'Expected one A100, got {gpu}'
    print('GPU',gpu,flush=True)
    subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
    stage=Path('/content/kaggle_input/datasets')/BENCH_DATASET
    subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-p',str(stage),'--unzip','-q'],check=True)
    # Frozen members protect against accidental edits in a concurrent local session.
    import hashlib
    for name,digest in json.loads((stage/'members.json').read_text()).items():
        assert hashlib.sha256((stage/name).read_bytes()).hexdigest()==digest,name
    queue=json.loads((stage/'queue.json').read_text())
    assert queue['execution_cap_minutes']==520 and queue['hard_cap_minutes']==530
    for name in ('setup_download.py','setup_install.py'):
        print('SETUP',name,flush=True)
        exec(compile((stage/name).read_text(),str(stage/name),'exec'),globals())
    shutil.copy2(stage/'run_bench.py','/content/run_structural_bench.py')
    for phase in queue['phases']:
        config=queue['configs'][phase]
        by_gpu=config.pop('time_scale_by_gpu',None)
        if by_gpu:
            hits=[k for k in by_gpu if k in gpu]
            assert len(hits)==1, f'No unique time_scale for GPU {gpu}: {by_gpu}'
            config['time_scale']=by_gpu[hits[0]]
            config['time_scale_gpu']=hits[0]
            print('TIME_SCALE',hits[0],config['time_scale'],flush=True)
        cfgpath=Path('/content')/(phase+'-config.json')
        cfgpath.write_text(json.dumps(config,indent=2))
        out=Path('/content/working')/phase
        assert not out.exists(), 'Never overwrite an attempted phase'
        env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}
        env.update(GEMMA_BENCH_CONFIG=str(cfgpath),GEMMA_BENCH_OUT=str(out),
                   GEMMA_BENCH_INPUT_ROOT='/content/kaggle_input',GEMMA_BENCH_AGENTS=str(out/'agents'))
        print('PHASE_START',phase,config['bundles'],len(config['tasks']),flush=True)
        with open('/content/structural-'+phase+'.log','w') as log:
            proc=subprocess.Popen([PY,'-u','/content/run_structural_bench.py',LABEL,BENCH_DATASET,HELDOUT_DATASET],
                stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True)
            while proc.poll() is None:
                time.sleep(30)
                if time.monotonic()-START>520*60:
                    os.killpg(proc.pid,signal.SIGTERM)
                    try:proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                    (DEST/'cutoff.json').write_text(json.dumps({'phase':phase,'state':'INCOMPLETE'}))
                    break
                rows=read_progress(out)
                print('PROGRESS',phase,json.dumps({'returned':len(rows),
                    'resolved':sum(r.get('resolved') is True for r in rows),
                    'exceptions':sum(bool(r.get('exception')) for r in rows),
                    'skipped':sum(bool(r.get('skipped')) for r in rows)}),flush=True)
        rows=read_progress(out)
        expected={(t,b) for t in config['tasks'] for b in config['bundles']}
        observed={(r['task'],r['bundle']) for r in rows}
        bad=[r for r in rows if r.get('exception') or r.get('skipped') or r.get('test_exit_code')==2
             or any(s in (r.get('test_output_tail') or '') for s in ('ConftestImportFailure','ImportError while loading conftest','ERROR collecting'))]
        capture()
        if proc.returncode or observed!=expected or bad:
            raise RuntimeError(f'{phase}: incomplete/infrastructure result; next phase not launched (exit={proc.returncode}, rows={len(rows)}, bad={len(bad)})')
    (DEST/'queue-complete.json').write_text(json.dumps({'state':'COMPLETE_AWAITING_READOUT','at':time.time()}))
except BaseException:
    (DEST/'error.txt').write_text(traceback.format_exc())
    raise
finally:
    try:
        capture()
    finally:
        print('Initial queue ended; releasing GPU. Full54 awaits reviewed sanity results.',flush=True)
        runtime.unassign()
