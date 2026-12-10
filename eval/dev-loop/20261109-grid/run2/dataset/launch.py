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

LABEL='grid-run2-v2r-t512-c44-and-v2r-t2048-c44-20261111'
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


# --- evidence (spliced into launch.py by prepare_screen.py; edit here, not in a staged copy) ---
# Replaces launch.py's capture(), which copied the whole /content/working tree (including every bundle's ~1 GB
# adapter copy, one per held-out group) into DEST, zipped it and pushed it to the shared gemma-colab-bench dataset
# with a 180 s timeout. On 2026-10-18 a LoRA run finished 108/108 rows and then died before EVIDENCE_UPLOAD.
# Now: a small snapshot (summaries, status, log tails) goes to a per-run private dataset every CHECKPOINT_SECONDS and
# first thing at capture; the full zip follows, without adapter weights, symlinks or files over MAX_EVIDENCE_BYTES
# (their sha256 goes in excluded-manifest.json). Every Kaggle version keeps snapshot.zip, so the latest version of
# EVIDENCE_DATASET always has readable results. Nothing here may crash the run except capture()'s full-upload failure.
import hashlib, json, os, shutil, subprocess, threading, time, traceback, zipfile
from pathlib import Path, PurePosixPath
EVIDENCE_DATASET='raydestar/gemma-bench-5526b4ff4f'
CONTENT=Path('/content')
WORK=CONTENT/'working'
EVBOX=CONTENT/'evidence-upload'
CHECKPOINT_SECONDS=20*60
MAX_EVIDENCE_BYTES=50*1024*1024
LOG_TAIL_BYTES=512*1024
UPLOAD_RETRY_SECONDS=45
UPLOAD_LOCK=threading.Lock()
FINAL=threading.Event()
EVIDENCE_STATE={'created':False,'uploads':0,'full_ok':False,'hashes':{}}


def evidence_skip(arc,size):
    """Why a file stays out of the evidence zip (None = include). arc is its path inside the zip."""
    parts=PurePosixPath(arc).parts
    if arc.endswith('.safetensors'):
        return 'adapter weights'
    if any(p=='adapters' and i>=2 and parts[i-2]=='agents' for i,p in enumerate(parts)):
        return 'bundle adapter dir'
    if size>MAX_EVIDENCE_BYTES:
        return 'over size cap'
    return None


def file_sha256(path):
    st=path.stat()
    key=(str(path),st.st_size,st.st_mtime_ns)
    if key not in EVIDENCE_STATE['hashes']:
        digest=hashlib.sha256()
        with open(path,'rb') as handle:
            for chunk in iter(lambda:handle.read(1<<20),b''):
                digest.update(chunk)
        EVIDENCE_STATE['hashes'][key]=digest.hexdigest()
    return EVIDENCE_STATE['hashes'][key]


def walk_files(root,prefix):
    """(arc, path) for every file and symlink under root, without following links."""
    out=[]
    if not root.is_dir():
        return out
    for here,dirs,files in os.walk(root,followlinks=False):
        base=Path(here)
        for name in sorted(files)+sorted(d for d in dirs if (base/d).is_symlink()):
            path=base/name
            out.append((prefix+path.relative_to(root).as_posix(),path))
        dirs.sort()
    return out


def evidence_sources(include_work=True):
    out=[(p.name,p) for p in sorted(DEST.iterdir()) if p.is_file()] if DEST.is_dir() else []
    for p in [MARK,*sorted(CONTENT.glob('structural-*.log')),*sorted(CONTENT.glob('*-config.json'))]:
        if p.is_file():
            out.append((p.name,p))
    return out+(walk_files(WORK,'working/') if include_work else [])


def resources(tag):
    try:
        disk=shutil.disk_usage(str(CONTENT))
        mem={}
        try:
            for line in Path('/proc/meminfo').read_text().splitlines():
                key,value=line.split(':',1)
                mem[key]=int(value.split()[0])//1024
        except (OSError,ValueError):
            pass
        work=sum(p.stat().st_size for _,p in walk_files(WORK,'') if not p.is_symlink())
        info={'tag':tag,'disk_free_mb':disk.free>>20,'disk_total_mb':disk.total>>20,
              'mem_available_mb':mem.get('MemAvailable'),'mem_total_mb':mem.get('MemTotal'),
              'working_mb':work>>20,'elapsed_min':round((time.monotonic()-START)/60,1)}
    except Exception as exc:
        info={'tag':tag,'error':repr(exc)}
    print('EVIDENCE_RESOURCES',json.dumps(info),flush=True)
    return info


def summary_files():
    return sorted(WORK.glob('*/summary.json'))+sorted(WORK.glob('*/groups/*/summary.json'))


def read_json_bytes(path):
    """Summary bytes, re-read briefly if the bench is mid-write (it rewrites summary.json in place)."""
    data=path.read_bytes()
    for _ in range(3):
        try:
            json.loads(data)
            break
        except ValueError:
            time.sleep(1)
            data=path.read_bytes()
    return data


def write_status(tag):
    rows={}
    for path in summary_files():
        try:
            for row in json.loads(read_json_bytes(path)).get('runs',[]):
                rows.setdefault((row.get('task'),row.get('bundle')),row)
        except Exception:
            pass
    per={}
    for row in rows.values():
        b=per.setdefault(str(row.get('bundle')),{'returned':0,'resolved':0,'exceptions':0,'skipped':0})
        b['returned']+=1
        b['resolved']+=row.get('resolved') is True
        b['exceptions']+=bool(row.get('exception'))
        b['skipped']+=bool(row.get('skipped'))
    status={'label':LABEL,'evidence_dataset':EVIDENCE_DATASET,'tag':tag,'at':time.time(),
            'elapsed_min':round((time.monotonic()-START)/60,1),'per_bundle':per,
            'state_files':sorted(p.name for p in DEST.iterdir() if p.is_file()) if DEST.is_dir() else []}
    DEST.mkdir(parents=True,exist_ok=True)
    (DEST/'run-status.json').write_text(json.dumps(status,indent=1))
    return status


def fresh(folder):
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return folder


def tail(path):
    size=path.stat().st_size
    with open(path,'rb') as handle:
        if size>LOG_TAIL_BYTES:
            handle.seek(size-LOG_TAIL_BYTES)
            return b'[snapshot: last %d of %d bytes]\n' % (LOG_TAIL_BYTES,size)+handle.read()
        return handle.read()


def build_snapshot(tag,final=False):
    status=write_status(tag)
    path=fresh(EVBOX/('snap-'+tag))/'snapshot.zip'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for arc,p in evidence_sources(include_work=False):
            if p.name.endswith('.log'):
                z.writestr(arc,tail(p))
            elif p.stat().st_size<=MAX_EVIDENCE_BYTES:
                z.write(p,arc)
        for p in summary_files():
            if p.stat().st_size<=MAX_EVIDENCE_BYTES:
                z.writestr('working/'+p.relative_to(WORK).as_posix(),read_json_bytes(p))
        for p in sorted(WORK.glob('*/stall_dumps.txt')):
            z.writestr('working/'+p.relative_to(WORK).as_posix(),tail(p))
        z.writestr('snapshot-info.json',json.dumps({'label':LABEL,'tag':tag,'final':final,'at':time.time(),
            'elapsed_min':status['elapsed_min'],'per_bundle':status['per_bundle']},indent=1))
    return path


def build_full_zip(folder):
    manifest=[]
    path=folder/'evidence.zip'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
        for arc,p in evidence_sources():
            try:
                if p.is_symlink():
                    manifest.append({'path':arc,'reason':'symlink','target':os.readlink(p)})
                    continue
                size=p.stat().st_size
                why=evidence_skip(arc,size)
                if why:
                    manifest.append({'path':arc,'bytes':size,'sha256':file_sha256(p),'reason':why})
                    if why=='over size cap' and arc.endswith(('.log','.txt','.jsonl')):
                        z.writestr(arc+'.tail',tail(p))
                else:
                    z.write(p,arc)
            except FileNotFoundError:
                manifest.append({'path':arc,'reason':'vanished during capture'})
        z.writestr('excluded-manifest.json',json.dumps(manifest,indent=1))
    return path,manifest


def kaggle_publish(folder,message,timeout):
    """New version of EVIDENCE_DATASET from folder (create on first use). Returns (ok, detail); never raises."""
    owner,slug=EVIDENCE_DATASET.split('/')
    (folder/'dataset-metadata.json').write_text(json.dumps({'title':slug,'id':EVIDENCE_DATASET,'isPrivate':True,
        'licenses':[{'name':'other'}]}))
    exe=shutil.which('kaggle') or 'kaggle'
    detail=''
    for attempt in range(3):
        if attempt:
            time.sleep(UPLOAD_RETRY_SECONDS)
        for mode in (['version'] if EVIDENCE_STATE['created'] else ['create','version']):
            cmd=[exe,'datasets',mode,'-p',str(folder),'--dir-mode','zip']+(['-m',message] if mode=='version' else [])
            try:
                r=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout)
                text=(r.stdout or '')+(r.stderr or '')
                ok=r.returncode==0 and 'error' not in text.lower()
                detail=f'{mode} rc={r.returncode} {text[-800:]}'
            except Exception as exc:
                ok,detail=False,f'{mode} {exc!r}'
            if ok:
                if mode=='version' and not EVIDENCE_STATE['created']:
                    print('EVIDENCE_SLUG_EXISTS',EVIDENCE_DATASET,'create refused, versioned an existing dataset',flush=True)
                EVIDENCE_STATE['created']=True
                EVIDENCE_STATE['uploads']+=1
                return True,detail
    return False,detail


def snapshot_upload(tag,final=False):
    try:
        path=build_snapshot(tag,final)
        ok,detail=kaggle_publish(path.parent,f'{LABEL} snapshot {tag}',300)
        print('EVIDENCE_SNAPSHOT',tag,'ok' if ok else 'FAILED',EVIDENCE_DATASET,path.stat().st_size,
              '' if ok else detail[-500:],flush=True)
        return path,ok
    except Exception:
        print('EVIDENCE_SNAPSHOT',tag,'ERROR',traceback.format_exc()[-1500:],flush=True)
        return None,False


def checkpoint_once(tag='periodic',lock_timeout=5):
    try:
        if FINAL.is_set() and EVIDENCE_STATE['full_ok']:
            return False  # a later snapshot-only version would hide the full zip from "latest"
        if not UPLOAD_LOCK.acquire(timeout=lock_timeout):
            print('EVIDENCE_SNAPSHOT',tag,'skipped (upload in progress)',flush=True)
            return False
        try:
            return snapshot_upload(tag)[1]
        finally:
            UPLOAD_LOCK.release()
    except BaseException:
        print('EVIDENCE_SNAPSHOT',tag,'ERROR',traceback.format_exc()[-1500:],flush=True)
        return False


def checkpoint_loop():
    while True:
        try:
            time.sleep(CHECKPOINT_SECONDS)
            if not FINAL.is_set():
                checkpoint_once('periodic')
        except BaseException:
            print('EVIDENCE_SNAPSHOT loop ERROR',traceback.format_exc()[-800:],flush=True)


def capture():
    FINAL.set()
    EVIDENCE_STATE['full_ok']=False
    locked=UPLOAD_LOCK.acquire(timeout=600)
    try:
        resources('before snapshot')
        snap,snap_ok=snapshot_upload('final',True)
        resources('before zip')
        folder=fresh(EVBOX/'full')
        if snap:
            shutil.copy2(snap,folder/'snapshot.zip')
        path,manifest=build_full_zip(folder)
        size=path.stat().st_size
        print('EVIDENCE_ZIP',size,'bytes; excluded',len(manifest),'files',
              sum(m.get('bytes',0) for m in manifest),'bytes',flush=True)
        ok,detail=kaggle_publish(folder,LABEL,max(600,300+size//2_000_000))
        EVIDENCE_STATE['full_ok']=ok
        print('EVIDENCE_UPLOAD',0 if ok else 1,EVIDENCE_DATASET,detail[-1500:],flush=True)
        if not ok:
            raise RuntimeError('Evidence upload failed (snapshot '+('uploaded' if snap_ok else 'NOT uploaded')+
                               f'); local {path} preserved until runtime release')
    finally:
        if locked:
            UPLOAD_LOCK.release()


def release_cap():
    # Unchanged deadline (530 min); a last snapshot is attempted from 526 min and abandoned at the deadline.
    time.sleep(max(0,526*60-(time.monotonic()-START)))
    last=threading.Thread(target=checkpoint_once,args=('cap',60),daemon=True)
    last.start()
    last.join(timeout=max(0,530*60-(time.monotonic()-START)))
    print('Hard allocation cap: releasing runtime. The meter may rest.',flush=True)
    runtime.unassign()
# --- end evidence ---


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
threading.Thread(target=checkpoint_loop,daemon=True).start()
try:
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],text=True).strip()
    assert 'A100' in gpu and len(gpu.splitlines())==1, f'Expected one A100, got {gpu}'
    print('GPU',gpu,flush=True)
    subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
    stage=Path('/content/kaggle_input/datasets')/BENCH_DATASET
    if subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-p',str(stage),'--unzip','-q']).returncode or not (stage/'members.json').is_file():
        print('BENCH_DOWNLOAD archive unavailable; fetching members one by one',flush=True)
        def _one(name):
            for attempt in range(6):
                if subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-f',name,'-p',str(stage),'-q','--force']).returncode==0 and (stage/name).is_file():
                    return
                time.sleep(min(300,30*2**attempt))
            raise RuntimeError('Could not fetch bench member '+name)
        _one('members.json')
        for _name in json.loads((stage/'members.json').read_text()):
            _one(_name)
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
        FINAL.clear()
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
