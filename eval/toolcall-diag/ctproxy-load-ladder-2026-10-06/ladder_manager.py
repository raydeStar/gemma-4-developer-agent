"""Finite CT-PROXY load ladder. Owns receipts and signals only owned groups."""
import datetime
import hashlib
import json
import os
import pathlib
import re
import signal
import subprocess
import time


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()


def atomic(file, value):
    temporary = file.with_name(file.name+'.tmp-'+str(os.getpid()))
    temporary.write_text(json.dumps(value,indent=2)); os.replace(temporary,file)


def sample_gpu():
    output = subprocess.run(['nvidia-smi','--query-gpu=memory.total,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=4)
    result = {'at_utc':now(),'exit_code':output.returncode,'raw_NVML':output.stdout.strip()}
    if output.returncode == 0:
        total,used,free,utilization = map(float,output.stdout.strip().split(','))
        result.update(total_MiB=total,used_MiB=used,free_MiB=free,utilization_percent=utilization)
    return result


def baseline_gpu():
    result = sample_gpu()
    compute = subprocess.run(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5)
    result['Linux_compute_processes_raw'] = compute.stdout.strip()
    host = subprocess.run(['/mnt/c/Windows/System32/nvidia-smi.exe'],capture_output=True,text=True,timeout=10)
    result['Windows_GPU_owners_table'] = host.stdout
    result['Windows_owners'] = []
    for line in host.stdout.splitlines():
        match = re.match(r'\|\s+0\s+(?:N/A|\d+)\s+(?:N/A|\d+)\s+(\d+)\s+(C\+G|C|G)\s+(.+?)\s+(N/A|\d+MiB)\s+\|',line)
        if match: result['Windows_owners'].append({'pid':int(match[1]),'type':match[2],'name':match[3].strip(),'MiB':match[4]})
    result['owner_memory_limit'] = 'WDDM owner MiB may be N/A; no per-process attribution inferred.'
    return result


def main():
    directory = pathlib.Path(__file__).resolve().parent
    plan = json.loads((directory/'plan.json').read_text())
    deadline = datetime.datetime.fromisoformat(plan['evaluation_deadline_utc']).timestamp()
    python = '/tmp/ctproxy-owner-resume-2026-10-06/env/bin/python'
    assert not (directory/'ladder-terminal.json').exists(),'Preserve prior ladder; no implicit rerun.'
    assert json.loads((directory/'preflight-receipt.json').read_text())['status']=='CPU_SOURCE_ADMISSION_PASS'
    assert json.loads((directory/'CPU-checks-receipt.json').read_text())['status']=='CPU_IMPORT_AND_SPAWN_PASS'
    ledger = {'label':'CT-PROXY','owner_pid':os.getpid(),'started_utc':now(),'plan_sha256':hashlib.sha256((directory/'plan.json').read_bytes()).hexdigest(),'rungs':[],'highest_ready_context':None,'status':'RUNNING','owned_signals_only':True}
    atomic(directory/'ladder-progress.json',ledger)
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='0',VLLM_WORKER_MULTIPROC_METHOD='spawn',VLLM_CACHE_ROOT='/tmp/ctproxy-owner-resume-2026-10-06/vllm-cache',HF_HOME='/tmp/ctproxy-owner-resume-2026-10-06/hf-cache',TMPDIR='/tmp/ctproxy-owner-resume-2026-10-06/tmp')
    env.pop('PYTHONPATH',None)
    memory_error_pattern = re.compile(r'OutOfMemoryError|CUDA out of memory|No available memory for.*cache|[Nn]ot enough memory.*cache|Free memory on device.*startup.*|[Ii]nsufficient.*memory|To serve at least one request with the model.s max seq len')
    unsupported_pattern = re.compile(r'(?:offload|UVA).*?(?:not supported|unsupported|NotImplemented)|(?:not supported|unsupported|NotImplemented).*?(?:offload|UVA)',re.I)
    latest_ready = None
    def announce(value): print('LADDER_EVENT '+json.dumps(value),flush=True)
    def save(): atomic(directory/'ladder-progress.json',ledger)
    def run_rung(offload,context,lane,decision):
        if time.time() >= deadline: return {'status':'TOTAL_CAP','memory_failure':False}
        validation = subprocess.run([python,str(directory/'preflight.py'),'--verify'],capture_output=True,text=True,env=env,timeout=45)
        if validation.returncode: raise RuntimeError('UNEXPECTED_FILE_OR_COHORT_CHANGE '+validation.stderr)
        number = len(ledger['rungs'])+1
        attempt = directory/f'{number:02d}-{lane}-offload{offload:02d}-ctx{context}'
        attempt.mkdir(exist_ok=False)
        baseline = baseline_gpu(); atomic(attempt/'baseline.json',baseline)
        announce({'stage':'BASELINE','rung':attempt.name,'used_MiB':baseline.get('used_MiB'),'owners':baseline['Windows_owners']})
        receipt = {'label':'CT-PROXY','name':attempt.name,'owner_pid':os.getpid(),'started_utc':now(),'offload_GiB':offload,'context':context,'baseline':baseline,'state':{},'physical_GPU_samples':[],'status':'RUNNING','memory_failure':False,'actual_OOM_established':False,'authoritative_writer':'sole ladder manager; worker/runner writes no receipts','initialization_limit_seconds':900}
        ledger['rungs'].append({'name':attempt.name,'status':'RUNNING','offload_GiB':offload,'context':context}); save()
        start = time.monotonic(); last_progress = start; pinned_since = None; last_sample = 0
        position = 0; pending = ''; stop_reason = None; ready_handled = False; stop_command_time = None
        with (attempt/'terminal.log').open('w') as output:
            process = subprocess.Popen([python,str(directory/'runner.py'),'--offload',str(offload),'--context',str(context),'--attempt',str(attempt)],stdout=output,stderr=subprocess.STDOUT,env=env,start_new_session=True)
            receipt.update(runner_pid=process.pid,owned_pgid=process.pid)
            try:
                while process.poll() is None:
                    with (attempt/'terminal.log').open(errors='replace') as reader:
                        reader.seek(position); chunk=reader.read(); position=reader.tell()
                    pending += chunk
                    lines = pending.split('\n'); pending = lines.pop()
                    for line in lines:
                        if line.startswith('CTP_EVENT '):
                            event = json.loads(line[len('CTP_EVENT '):]); assert event['runner_pid']==process.pid
                            receipt['state'] = event['state']; last_progress=time.monotonic()
                            announce({'stage':event['state']['stage'],'rung':attempt.name,'rows':len(event['state'].get('rows',[])),'error':event['state'].get('error')})
                        elif 'INFO ' in line or '100% Completed' in line:
                            last_progress = time.monotonic()
                        if memory_error_pattern.search(line): receipt['memory_failure']=True
                        if 'OutOfMemoryError' in line or 'CUDA out of memory' in line: receipt['actual_OOM_established']=True
                        if unsupported_pattern.search(line): receipt['unsupported_offload']=True
                        if re.search(r'profiled with\s+[1-9]\d*\s+(?:video|image|audio)',line): stop_reason='UNEXPECTED_TEXT_ONLY_CONTROL_CHANGE'
                    current=time.monotonic()
                    if current-last_sample>=2:
                        sample = sample_gpu(); receipt['physical_GPU_samples'].append(sample); last_sample=current
                        if sample.get('free_MiB',1e9)<=256:
                            if pinned_since is None: pinned_since=current
                        else: pinned_since=None
                    stage = receipt['state'].get('stage')
                    if stage == 'READY' and not ready_handled:
                        ready_handled=True
                        ledger['highest_ready_context']=max(context,ledger['highest_ready_context'] or 0)
                        action=decision(context,offload)
                        atomic(attempt/'control.json',{'action':action,'at_utc':now()})
                        if action=='stop': stop_command_time=current
                        receipt['ready_action']=action; save()
                    if not ready_handled and pinned_since is not None and current-max(pinned_since,last_progress)>=300:
                        stop_reason='USER_MEMORY_FAILURE_SYSMEM_FALLBACK_CRAWL'
                        receipt.update(memory_failure=True,sysmem_crawl_rule={'low_free_memory_MiB_ceiling':256,'pinned_seconds':current-pinned_since,'no_log_progress_seconds':current-last_progress,'classification':'Owner-approved operational memory failure; shared-system-memory residency and actual CUDA OOM NOT established'})
                    if not ready_handled and current-start>=900: stop_reason='INITIALIZATION_900S_INTERRUPTED'
                    if time.time()>=deadline: stop_reason='TOTAL_CAP'
                    if stop_command_time and current-stop_command_time>=15: stop_reason='READY_LOAD_ONLY_COMPLETE_STOP'
                    atomic(attempt/'progress-receipt.json',receipt)
                    if stop_reason: break
                    time.sleep(.5)
            finally:
                try: os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: pass
                try: os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                if process.poll() is None: process.wait(timeout=5)
            # Consume final parent event after shutdown; never trust a child receipt.
            text=(attempt/'terminal.log').read_text(errors='replace')
            for line in text.splitlines():
                if line.startswith('CTP_EVENT '):
                    event=json.loads(line[len('CTP_EVENT '):]); assert event['runner_pid']==process.pid; receipt['state']=event['state']
            if memory_error_pattern.search(text): receipt['memory_failure']=True
            if 'OutOfMemoryError' in text or 'CUDA out of memory' in text: receipt['actual_OOM_established']=True
            if unsupported_pattern.search(text): receipt['unsupported_offload']=True
            loading=re.search(r'Model loading took ([0-9.]+) GiB memory and ([0-9.]+) seconds',text)
            receipt['framework_reported_loading_GiB']=float(loading[1]) if loading else None
            receipt['framework_reported_loading_seconds']=float(loading[2]) if loading else None
            stage=receipt['state'].get('stage')
            receipt['status']=stop_reason or ('READY_LOAD_ONLY_COMPLETE' if ready_handled and stage=='READY_LOAD_ONLY_COMPLETE' else ('COMPLETE' if stage=='ALL_WORK_COMPLETE' and process.returncode==0 else 'RECORDED_EXCEPTION'))
            receipt.update(finished_utc=now(),seconds=time.monotonic()-start,runner_returncode=process.returncode,ready=ready_handled)
            try: os.killpg(process.pid,0); receipt['owned_group_absent']=False
            except ProcessLookupError: receipt['owned_group_absent']=True
            samples=[row['used_MiB'] for row in receipt['physical_GPU_samples'] if 'used_MiB' in row]
            receipt['NVML_peak_MiB']=max(samples) if samples else None
            receipt['peak_scope']='2-second sampled whole-device usage; includes baseline/display and differs from framework allocation'
            atomic(attempt/'terminal-receipt.json',receipt)
            ledger['rungs'][-1]={key:receipt.get(key) for key in ('name','status','offload_GiB','context','seconds','ready','memory_failure','actual_OOM_established','framework_reported_loading_GiB','NVML_peak_MiB','owned_group_absent')}; save(); announce(ledger['rungs'][-1])
            assert receipt['owned_group_absent'],'Owned group remains; cannot overlap rungs.'
            return receipt
    try:
        working=None
        for offload in [0,2,4,6,8,10,12]:
            receipt=run_rung(offload,17408,'A1' if offload==0 else 'A2',lambda context,offload:'stop')
            if receipt.get('ready'): working=offload; latest_ready=receipt; break
            if receipt.get('unsupported_offload'): ledger['status']='UNSUPPORTED_OFFLOAD'; break
            if receipt['status']=='TOTAL_CAP': ledger['status']='TOTAL_CAP'; break
            if receipt['status']=='UNEXPECTED_TEXT_ONLY_CONTROL_CHANGE': raise RuntimeError(receipt['status'])
            if offload==0 and not receipt.get('memory_failure'):
                ledger['status']='A1_NON_MEMORY_ERROR_CANNOT_ENTER_CONDITIONAL_A2'; break
        if working is None:
            if ledger['status']=='RUNNING': ledger['status']='OFFLOAD_12_GiB_CEILING_WITHOUT_17408_READINESS'
        else:
            achieved_32=False
            for offload in range(working,25,2):
                receipt=run_rung(offload,32768,'A2-ctx',lambda context,offload:'evaluate')
                if receipt.get('ready'):
                    achieved_32=True; latest_ready=receipt; ledger['status']='COMPLETE' if receipt['status']=='COMPLETE' else receipt['status']; break
                if receipt.get('unsupported_offload'): ledger['status']='UNSUPPORTED_OFFLOAD'; break
                if receipt['status']=='TOTAL_CAP': ledger['status']='TOTAL_CAP'; break
                if receipt['status']=='UNEXPECTED_TEXT_ONLY_CONTROL_CHANGE': raise RuntimeError(receipt['status'])
            if not achieved_32 and ledger['status']=='RUNNING':
                # Necessary reload of the exact highest ready configuration after the context ladder.
                receipt=run_rung(working,17408,'EVAL-highest-context-reload',lambda context,offload:'evaluate')
                latest_ready=receipt; ledger['status']='COMPLETE_17408_32768_CEILING' if receipt['status']=='COMPLETE' else receipt['status']
        final_check=subprocess.run([python,str(directory/'preflight.py'),'--verify'],capture_output=True,text=True,env=env,timeout=45)
        if final_check.returncode: raise RuntimeError('UNEXPECTED_FILE_OR_PACKAGE_CHANGE '+final_check.stderr)
    except BaseException as error:
        ledger.update(status='BLOCKED_UNEXPECTED_CHANGE_OR_PROCESS_ERROR',error_type=type(error).__name__,error=str(error))
        raise
    finally:
        ledger.update(finished_utc=now(),post_stop_GPU=baseline_gpu(),reusable_overlay_retained='/tmp/ctproxy-owner-resume-2026-10-06',latest_ready_attempt=latest_ready.get('name') if latest_ready else None)
        atomic(directory/'ladder-terminal.json',ledger); announce({'stage':'LADDER_TERMINAL','status':ledger['status'],'rungs':len(ledger['rungs']),'highest_ready_context':ledger['highest_ready_context']})


if __name__ == '__main__': main()
