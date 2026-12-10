"""CT-PROXY v2: bounded, parent-owned receipts and explicit failure classes."""
import datetime
import hashlib
import json
import os
import pathlib
import re
import signal
import subprocess
import time


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def atomic(file, value):
    temporary = file.with_name(file.name + '.tmp-' + str(os.getpid()))
    temporary.write_text(json.dumps(value, indent=2))
    os.replace(temporary, file)


def sample_gpu():
    output = subprocess.run(['nvidia-smi', '--query-gpu=memory.total,memory.used,memory.free,utilization.gpu',
                             '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5)
    result = {'at_utc':now(), 'exit_code':output.returncode, 'raw_NVML':output.stdout.strip()}
    if output.returncode == 0:
        total, used, free, utilization = map(float, output.stdout.strip().split(','))
        result.update(total_MiB=total, used_MiB=used, free_MiB=free, utilization_percent=utilization)
    return result


def baseline_gpu():
    result = sample_gpu()
    compute = subprocess.run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory',
                              '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5)
    result['Linux_compute_processes_raw'] = compute.stdout.strip()
    host = subprocess.run(['/mnt/c/Windows/System32/nvidia-smi.exe'], capture_output=True, text=True, timeout=10)
    result['Windows_GPU_owners_table'] = host.stdout
    result['Windows_owners'] = []
    for line in host.stdout.splitlines():
        match = re.match(r'\|\s+0\s+(?:N/A|\d+)\s+(?:N/A|\d+)\s+(\d+)\s+(C\+G|C|G)\s+(.+?)\s+(N/A|\d+MiB)\s+\|', line)
        if match:
            result['Windows_owners'].append({'pid':int(match[1]), 'type':match[2], 'name':match[3].strip(), 'MiB':match[4]})
    result['owner_memory_limit'] = 'WDDM per-process resident MiB may be N/A; no inferred attribution.'
    return result


def admission(baseline):
    if baseline.get('exit_code') != 0 or 'free_MiB' not in baseline:
        return {'pass':False, 'failure_class':'OTHER', 'reason':'NVML baseline unavailable'}
    required = .90 * baseline['total_MiB'] + .25 * 1024
    return {'pass':baseline['free_MiB'] >= required, 'failure_class':None if baseline['free_MiB'] >= required else 'ADMISSION',
            'free_GiB':baseline['free_MiB']/1024, 'total_GiB':baseline['total_MiB']/1024,
            'required_free_GiB':required/1024, 'utilization':.90, 'margin_GiB':.25}


def classify(text, state, stop_reason, returncode):
    """Classify explicit evidence; only memory classes may advance the ladder."""
    if re.search(r'Free memory on device[^\n]+(?:on startup|startup)[^\n]+less than desired', text):
        return 'ADMISSION'
    error_text = '\n'.join(line for line in text.splitlines() if re.search(r'Error:|Exception:|NotImplementedError|unsupported|not supported', line, re.I))
    if re.search(r'(?:offload|UVA).*(?:not supported|unsupported|incompatible|NotImplemented)|(?:not supported|unsupported|incompatible|NotImplemented).*(?:offload|UVA)', error_text, re.I):
        return 'OFFLOAD_UNSUPPORTED'
    if stop_reason == 'CRAWL':
        return 'LOAD_OOM'
    if stop_reason in ('INITIALIZATION_LIMIT', 'TOTAL_CAP', 'UNEXPECTED_TEXT_ONLY_CONTROL_CHANGE'):
        return 'OTHER'
    if state.get('stage') in ('ALL_WORK_COMPLETE', 'READY_LOAD_ONLY_COMPLETE') and returncode == 0:
        return None
    if re.search(r'No available memory for.*cache|[Nn]ot enough memory.*cache|[Ii]nsufficient.*(?:KV|cache).*memory|To serve at least one request with the model.s max seq len|(?:max_model_len|max seq len).*(?:KV cache|cache capacity)', error_text):
        return 'KV_INSUFFICIENT'
    if re.search(r'OutOfMemoryError|CUDA out of memory', text):
        if state.get('stage') in ('ENGINE_RETURNED', 'READY', 'RUNTIME_EXCEPTION', 'REPLAY_ACTIVE', 'VIABILITY_ACTIVE'):
            return 'OTHER'
        profiling = re.search(r'profile_run|profile_memory|determine_available_memory|dummy_run|Model loading took [0-9.]+ GiB', text)
        return 'KV_INSUFFICIENT' if profiling else 'LOAD_OOM'
    return 'OTHER'


def main():
    directory = pathlib.Path(__file__).resolve().parent
    plan = json.loads((directory/'plan.json').read_text())
    deadline = datetime.datetime.fromisoformat(plan['evaluation_deadline_utc']).timestamp()
    python = '/tmp/ctproxy-owner-resume-2026-10-06/env/bin/python'
    assert not (directory/'ladder-terminal.json').exists(), 'Preserve previous run; no implicit repeat.'
    assert json.loads((directory/'preflight-receipt.json').read_text())['status'] == 'CPU_SOURCE_ADMISSION_PASS'
    assert json.loads((directory/'CPU-checks-receipt.json').read_text())['status'] == 'CPU_IMPORT_AND_SPAWN_PASS'
    ledger = {'label':'CT-PROXY', 'version':2, 'owner_pid':os.getpid(), 'started_utc':now(),
              'plan_sha256':hashlib.sha256((directory/'plan.json').read_bytes()).hexdigest(),
              'rungs':[], 'highest_ready_context':None, 'status':'RUNNING', 'owned_signals_only':True}
    env = os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', CUDA_VISIBLE_DEVICES='0',
               VLLM_WORKER_MULTIPROC_METHOD='spawn', VLLM_CACHE_ROOT='/tmp/ctproxy-owner-resume-2026-10-06/vllm-cache',
               HF_HOME='/tmp/ctproxy-owner-resume-2026-10-06/hf-cache', TMPDIR='/tmp/ctproxy-owner-resume-2026-10-06/tmp')
    env.pop('PYTHONPATH', None)
    def announce(value):
        print('LADDER_EVENT ' + json.dumps(value), flush=True)
    def save():
        atomic(directory/'ladder-progress.json', ledger)
    def verify():
        check = subprocess.run([python, str(directory/'preflight.py'), '--verify'], capture_output=True, text=True, env=env, timeout=45)
        if check.returncode:
            raise RuntimeError('UNEXPECTED_FILE_PACKAGE_OR_COHORT_CHANGE ' + check.stderr)
    def summarize(receipt):
        keys = ('name','status','failure_class','offload_GiB','context','achieved_context','seconds','ready',
                'framework_reported_loading_GiB','earlier_33_28_GiB_recurred','NVML_peak_MiB','actual_OOM_established','owned_group_absent')
        return dict({key:receipt.get(key) for key in keys}, baseline_MiB=receipt['baseline'].get('used_MiB'))
    def run_rung(offload, context, lane, action):
        if time.time() >= deadline:
            return {'status':'TOTAL_CAP','failure_class':'OTHER','ready':False}
        verify()
        attempt = directory / f'{len(ledger["rungs"])+1:02d}-{lane}-offload{offload:02d}-ctx{context}'
        attempt.mkdir(exist_ok=False)
        baseline = baseline_gpu()
        precheck = admission(baseline)
        atomic(attempt/'baseline.json', baseline)
        announce({'stage':'BASELINE','rung':attempt.name,'used_MiB':baseline.get('used_MiB'),
                  'admission':precheck,'owners':baseline['Windows_owners']})
        receipt = {'label':'CT-PROXY','name':attempt.name,'owner_pid':os.getpid(),'started_utc':now(),
                   'offload_GiB':offload,'context':context,'achieved_context':None,'baseline':baseline,'admission_precheck':precheck,
                   'state':{},'physical_GPU_samples':[],'initialization_limit_seconds':900,
                   'actual_OOM_established':False,'authoritative_writer':'sole ladder manager; runners/workers write no receipts'}
        if not precheck['pass']:
            receipt.update(status='PRECHECK_STOP_NO_LAUNCH',failure_class=precheck['failure_class'],seconds=0,
                           ready=False,framework_reported_loading_GiB=None,earlier_33_28_GiB_recurred=False,
                           NVML_peak_MiB=baseline.get('used_MiB'),owned_group_absent=True,finished_utc=now(),launched=False)
            atomic(attempt/'terminal-receipt.json', receipt)
            ledger['rungs'].append(summarize(receipt)); save(); announce(ledger['rungs'][-1])
            return receipt
        ledger['rungs'].append({'name':attempt.name,'status':'RUNNING','offload_GiB':offload,'context':context}); save()
        start = time.monotonic(); last_progress = start; pinned_since = None; last_sample = 0
        position = 0; pending = ''; stop_reason = None; ready_handled = False; stop_command_time = None
        with (attempt/'terminal.log').open('w') as output:
            process = subprocess.Popen([python,str(directory/'runner.py'),'--offload',str(offload),'--context',str(context),'--attempt',str(attempt)],
                                       stdout=output,stderr=subprocess.STDOUT,env=env,start_new_session=True)
            receipt.update(launched=True,runner_pid=process.pid,owned_pgid=process.pid)
            try:
                while process.poll() is None:
                    with (attempt/'terminal.log').open(errors='replace') as reader:
                        reader.seek(position); chunk=reader.read(); position=reader.tell()
                    pending += chunk
                    lines = pending.split('\n'); pending = lines.pop()
                    for line in lines:
                        if line.startswith('CTP_EVENT '):
                            event=json.loads(line[len('CTP_EVENT '):]); assert event['runner_pid']==process.pid
                            receipt['state']=event['state']; last_progress=time.monotonic()
                            announce({'stage':event['state']['stage'],'rung':attempt.name,'rows':len(event['state'].get('rows',[])),'error':event['state'].get('error')})
                        elif 'INFO ' in line or '100% Completed' in line:
                            last_progress=time.monotonic()
                        if re.search(r'profiled with\s+[1-9]\d*\s+(?:video|image|audio)',line):
                            stop_reason='UNEXPECTED_TEXT_ONLY_CONTROL_CHANGE'
                    current=time.monotonic()
                    if current-last_sample >= 2:
                        sample=sample_gpu(); receipt['physical_GPU_samples'].append(sample); last_sample=current
                        if sample.get('free_MiB',1e9) <= 256:
                            if pinned_since is None: pinned_since=current
                        else:
                            pinned_since=None
                    if receipt['state'].get('stage')=='READY' and not ready_handled:
                        ready_handled=True; receipt['achieved_context']=context
                        ledger['highest_ready_context']=max(context,ledger['highest_ready_context'] or 0)
                        atomic(attempt/'control.json',{'action':action,'at_utc':now()})
                        if action=='stop': stop_command_time=current
                        receipt['ready_action']=action; save()
                    if not ready_handled and pinned_since is not None and current-max(pinned_since,last_progress) >= 300:
                        stop_reason='CRAWL'
                        receipt['crawl_evidence']={'free_MiB_ceiling':256,'pinned_seconds':current-pinned_since,
                                                   'no_progress_seconds':current-last_progress,'actual_cuda_OOM_established':False}
                    if not ready_handled and current-start >= 900: stop_reason='INITIALIZATION_LIMIT'
                    if time.time() >= deadline: stop_reason='TOTAL_CAP'
                    if stop_command_time and current-stop_command_time >= 15: stop_reason='READY_LOAD_ONLY_COMPLETE_STOP'
                    atomic(attempt/'progress-receipt.json', receipt)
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
        text=(attempt/'terminal.log').read_text(errors='replace')
        for line in text.splitlines():
            if line.startswith('CTP_EVENT '):
                event=json.loads(line[len('CTP_EVENT '):]); assert event['runner_pid']==process.pid; receipt['state']=event['state']
        loading=re.search(r'Model loading took ([0-9.]+) GiB memory and ([0-9.]+) seconds',text)
        receipt['framework_reported_loading_GiB']=float(loading[1]) if loading else None
        receipt['framework_reported_loading_seconds']=float(loading[2]) if loading else None
        receipt['earlier_33_28_GiB_recurred']=bool(loading and abs(float(loading[1])-33.28)<.005)
        receipt['failure_class']=classify(text,receipt['state'],stop_reason,process.returncode)
        receipt['status']=stop_reason or ('COMPLETE' if receipt['state'].get('stage')=='ALL_WORK_COMPLETE' and process.returncode==0 else
                                         'READY_LOAD_ONLY_COMPLETE' if receipt['state'].get('stage')=='READY_LOAD_ONLY_COMPLETE' and process.returncode==0 else 'RECORDED_EXCEPTION')
        receipt.update(finished_utc=now(),seconds=time.monotonic()-start,runner_returncode=process.returncode,ready=ready_handled,
                       actual_OOM_established=bool(re.search(r'OutOfMemoryError|CUDA out of memory',text)))
        try: os.killpg(process.pid,0); receipt['owned_group_absent']=False
        except ProcessLookupError: receipt['owned_group_absent']=True
        samples=[row['used_MiB'] for row in receipt['physical_GPU_samples'] if 'used_MiB' in row]
        receipt['NVML_peak_MiB']=max(samples+[baseline['used_MiB']])
        receipt['peak_scope']='2-second sampled whole-device usage including display; distinct from framework allocation'
        atomic(attempt/'terminal-receipt.json',receipt)
        ledger['rungs'][-1]=summarize(receipt); save(); announce(ledger['rungs'][-1])
        assert receipt['owned_group_absent'],'Owned group survives; cannot start another rung.'
        verify()
        return receipt
    def must_stop(receipt):
        if receipt.get('failure_class') not in ('LOAD_OOM','KV_INSUFFICIENT'):
            ledger['status']='STOP_' + (receipt.get('failure_class') or receipt['status'])
            ledger['stop_rung']=receipt.get('name')
            return True
        return False
    save()
    try:
        working=None
        for offload in plan['stage1_offload_GiB']:
            receipt=run_rung(offload,17408,'stage1','stop')
            if receipt.get('ready') and receipt.get('failure_class') is None:
                working=offload; break
            if must_stop(receipt): break
        if working is None:
            if ledger['status']=='RUNNING': ledger['status']='STAGE1_12_GiB_CEILING_WITHOUT_READINESS'
        else:
            reached_32=False
            for offload in range(working,21,2):
                receipt=run_rung(offload,32768,'stage2','evaluate')
                if receipt.get('ready'):
                    reached_32=True
                    ledger['status']='COMPLETE' if receipt['status']=='COMPLETE' and receipt['failure_class'] is None else 'STOP_'+(receipt['failure_class'] or receipt['status'])
                    ledger['evaluation_rung']=receipt.get('name'); break
                if must_stop(receipt): break
            if not reached_32 and ledger['status']=='RUNNING':
                # Reload the exact passing context for the authorized highest-context replay.
                receipt=run_rung(working,17408,'stage3-highest-context-reload','evaluate')
                ledger['status']='COMPLETE_17408_STAGE2_CEILING' if receipt['status']=='COMPLETE' and receipt['failure_class'] is None else 'STOP_'+(receipt['failure_class'] or receipt['status'])
                ledger['evaluation_rung']=receipt.get('name')
        verify()
    except BaseException as error:
        ledger.update(status='STOP_OTHER',error_type=type(error).__name__,error=str(error))
        raise
    finally:
        ledger.update(finished_utc=now(),post_stop_GPU=baseline_gpu(),reusable_overlay_retained='/tmp/ctproxy-owner-resume-2026-10-06')
        atomic(directory/'ladder-terminal.json',ledger)
        announce({'stage':'LADDER_TERMINAL','status':ledger['status'],'rungs':len(ledger['rungs']),'highest_ready_context':ledger['highest_ready_context']})


if __name__ == '__main__':
    main()
