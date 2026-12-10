def main():
    import datetime,hashlib,json,os,pathlib,re,signal,subprocess,time
    import sys
    parent=pathlib.Path(__file__).resolve().parent
    offload=int(sys.argv[1])
    assert offload in (0,4,8)
    d=parent/('A1-gpu-only' if offload==0 else 'A2-offload-'+str(offload)+'GiB')
    d.mkdir(exist_ok=False)
    e=pathlib.Path('/tmp/ctproxy-owner-resume-2026-10-06')
    deadline=datetime.datetime.fromisoformat('2026-10-06T22:27:00+00:00').timestamp()
    now=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
    assert not (d/'terminal-receipt.json').exists(),'One attempt only; terminal receipt exists'
    cpu=json.loads((parent/'CPU-checks-receipt.json').read_text())
    source=json.loads((parent/'source-admission.json').read_text())
    assert cpu['status']=='CPU_IMPORT_AND_SPAWN_PASS' and source['status']=='PASS'
    assert hashlib.sha256((parent/'runner.py').read_bytes()).hexdigest()==cpu['runner_sha256']
    env=os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(parent),HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='0',VLLM_CACHE_ROOT=str(e/'vllm-cache'),HF_HOME=str(e/'hf-cache'),TMPDIR=str(e/'tmp'),VLLM_WORKER_MULTIPROC_METHOD='spawn')
    (e/'tmp').mkdir(exist_ok=True)
    receipt={'label':'CT-PROXY TEXT_ONLY','owner_pid':os.getpid(),'started_utc':now(),'deadline_utc':'2026-10-06T22:27:00+00:00','status':'STARTING','state':{},'physical_GPU_samples':[],'authoritative_writer':'sole supervisor PID; atomic terminal write once','prior_worker_A1_FAILED':'NON_AUTHORITATIVE; preserved unchanged','model_load_attempt_cap':1,'offload_GiB':offload}
    def atomic(name):
        temporary=d/(name+'.tmp-'+str(os.getpid()))
        temporary.write_text(json.dumps(receipt,indent=2));os.replace(temporary,d/name)
    atomic('progress-receipt.json')
    stop_reason=None; position=0; pending='';last_sample=0;load_started=None;engine_returned=None
    pattern=re.compile(r'profiled with\s+([1-9][0-9]*)\s+(?:video|image|audio)')
    with (d/'terminal.log').open('w') as log:
        p=subprocess.Popen([str(e/'env/bin/python'),str(parent/'runner.py'),'--offload',str(offload)],stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True)
        receipt.update(runner_pid=p.pid,owned_pgid=p.pid,status='RUNNING');atomic('progress-receipt.json')
        def consume():
            nonlocal position,pending,load_started,engine_returned,stop_reason
            with (d/'terminal.log').open() as reader:
                reader.seek(position);chunk=reader.read();position=reader.tell()
            pending+=chunk
            complete=pending.split('\n');pending=complete.pop()
            for line in complete:
                if pattern.search(line): stop_reason='UNEXPECTED_MULTIMODAL_PROFILE_STOP'
                if line.startswith('CTP_EVENT '):
                    event=json.loads(line[len('CTP_EVENT '):])
                    assert event['runner_pid']==p.pid,'Child attempted to clobber parent events'
                    receipt['state']=event['state']
                    stage=event['state']['stage']
                    if stage=='LOAD_STARTED' and load_started is None: load_started=time.monotonic()
                    if stage=='ENGINE_RETURNED' and engine_returned is None: engine_returned=time.monotonic()
                    print(json.dumps({'checkpoint_stage':stage,'rows':len(event['state'].get('rows',[])),'at_utc':now(),'error':event['state'].get('error')}),flush=True)
                    atomic('progress-receipt.json')
        while p.poll() is None:
            consume()
            t=time.monotonic()
            if t-last_sample>=2:
                try:
                    sample=subprocess.run(['nvidia-smi','--query-gpu=memory.total,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=2)
                    row={'at_utc':now(),'exit_code':sample.returncode,'raw_NVML':sample.stdout.strip()}
                    if sample.returncode==0:
                        parts=sample.stdout.strip().split(',')
                        row.update(total_MiB=float(parts[0]),used_MiB=float(parts[1]),free_MiB=float(parts[2]),utilization_percent=float(parts[3]))
                    receipt['physical_GPU_samples'].append(row)
                except Exception as error: receipt['physical_GPU_samples'].append({'at_utc':now(),'telemetry_error':str(error)})
                last_sample=t;atomic('progress-receipt.json')
            if time.time()>=deadline: stop_reason='EVALUATION_DEADLINE_INTERRUPTED'
            if load_started is not None and engine_returned is None and t-load_started>=300: stop_reason='LOAD_300S_INTERRUPTED'
            if engine_returned is not None and receipt['state'].get('stage')=='ENGINE_RETURNED' and t-engine_returned>=60: stop_reason='TEXT_READINESS_60S_INTERRUPTED'
            if stop_reason: break
            time.sleep(.5)
        consume()
        receipt['status']=stop_reason or ('COMPLETE' if p.returncode==0 and receipt['state'].get('stage')=='ALL_WORK_COMPLETE' else 'RECORDED_EXCEPTION_OR_INCOMPLETE')
        try:os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:pass
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        if p.poll() is None:p.wait(timeout=5)
        receipt['runner_returncode']=p.returncode
        try:os.killpg(p.pid,0);receipt['owned_group_absent']=False
        except ProcessLookupError:receipt['owned_group_absent']=True
    receipt['finished_utc']=now()
    valid=[s['used_MiB'] for s in receipt['physical_GPU_samples'] if 'used_MiB' in s]
    receipt['sampled_physical_peak_used_MiB']=max(valid) if valid else None
    receipt['peak_limitation']='NVML samples at2-second intervals; not continuous peak and separate from framework allocation'
    receipt['elapsed_seconds']=(datetime.datetime.fromisoformat(receipt['finished_utc'])-datetime.datetime.fromisoformat(receipt['started_utc'])).total_seconds()
    atomic('terminal-receipt.json')
    print(json.dumps({'terminal_status':receipt['status'],'stage':receipt['state'].get('stage'),'rows':len(receipt['state'].get('rows',[])),'owned_group_absent':receipt['owned_group_absent'],'elapsed_seconds':receipt['elapsed_seconds'],'error':receipt['state'].get('error')}),flush=True)

if __name__=='__main__':main()
