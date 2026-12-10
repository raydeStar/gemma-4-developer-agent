"""Start one owned model service for the authorized fallback, with a four-hour independent cutoff."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
HOST='172.27.176.1';PORT=8022
MODEL=ROOT/'official/gguf-standin/gemma-4-31B_q4_0-it.gguf'
DRAFT=ROOT/'official/gguf-standin/qat-assistant-q4_0.gguf'
SERVER=ROOT/'official/gguf-standin/llama-b11146-cuda12/llama-server.exe'
TEMPLATE=ROOT/'official/model/weights-v2/chat_template.jinja'

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def wsl(p):return '/mnt/c/'+str(p.resolve())[3:].replace('\\','/')

def main():
    # A terminal API-readiness decision is mandatory; never switch after seeing a repository outcome.
    decision=json.loads((OUT/'api-readiness-decision.json').read_text())
    assert decision['fallback_to_local'] and decision['repository_attempts']==0
    assert not (OUT/'local-runtime.json').exists(),'One authorized relaunch only'
    authorization=json.loads((OUT/'authorization.json').read_text())
    assert authorization['authorized_relaunches']==1 and authorization['vertex_allocation_usd']==0
    assert not (OUT/'relaunch-consumed.json').exists(),'Relaunch already consumed'
    # Exercise the real WSL metadata and dependency path before touching the GPU.
    subprocess.run(['wsl.exe','-d','Ubuntu-22.04','--exec','/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python',wsl(OUT/'panel_preflight.py'),'startup-preflight.json'],check=True,timeout=300)
    used=int(subprocess.run(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True).stdout.strip())
    assert used<=4096,'GPU already busy; preserve unrelated work'
    with socket.socket() as s:assert s.connect_ex((HOST,PORT))!=0,'Port already occupied'
    runtime={'backend':'llama.cpp Q4_0 stand-in, not competition runtime','at_utc':datetime.now(timezone.utc).isoformat(),
             'files':{str(p.relative_to(ROOT)):digest(p) for p in [MODEL,DRAFT,SERVER,TEMPLATE]},'gpu_used_before_mib':used,'mtp':True,
             'reasoning_budget':4096,'context':32768,'concurrency':1,'sampling':{'temperature':0.2,'top_p':0.95,'max_output_tokens':8192},
             'start_epoch':time.time(),'stop_at_epoch':min(time.time()+authorization['remaining_local_gpu_seconds'],datetime(2026,10,23,5,30,tzinfo=timezone.utc).timestamp())}
    key=secrets.token_hex(24)
    cmd=[str(SERVER),'-m',str(MODEL),'--alias','local-gemma4-31b-q4_0,gemma-4-31b-it-qat-w4a16-ct','--host',HOST,'--port',str(PORT),
         '-ngl','all','--fit','off','-c','32768','-np','1','-fa','on','-ctk','f16','-ctv','f16','-b','1024','-ub','256','-t','8','-tb','8',
         '--jinja','--no-webui','--no-context-shift','--perf','--reasoning-budget','4096','--chat-template-file',str(TEMPLATE),
         '--model-draft',str(DRAFT),'--spec-type','draft-mtp','--spec-draft-n-max','3','--spec-draft-ngl','all']
    runtime['command']=cmd
    prior=json.loads((ROOT/authorization['prior_path']/'local-runtime.json').read_text())
    assert runtime['files']==prior['files'] and cmd==prior['command'],'Backend changed since live readiness'
    runtime['prior_owned_seconds']=authorization['prior_local_gpu_seconds']
    runtime['cumulative_limit_seconds']=14400
    with (OUT/'local-runtime.json').open('x') as f:json.dump(runtime,f,indent=2)
    with (OUT/'relaunch-consumed.json').open('x') as f:json.dump({'at_utc':datetime.now(timezone.utc).isoformat(),'attempt':1},f)
    log=(OUT/'local-server.log').open('x');server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'LLAMA_API_KEY':key},creationflags=subprocess.CREATE_NO_WINDOW)
    watchdog_ready=OUT/'local-watchdog-ready.json'
    watchdog=subprocess.Popen([sys.executable,str(OUT/'owned_watchdog.py'),str(server.pid),str(runtime['stop_at_epoch']),str(watchdog_ready)],creationflags=subprocess.CREATE_NO_WINDOW)
    (OUT/'local-owned-processes.json').write_text(json.dumps({'server_pid':server.pid,'watchdog_pid':watchdog.pid,'stop_at_epoch':runtime['stop_at_epoch']},indent=2))
    outcome={'server_pid':server.pid,'state':'STARTING'}
    proc=None
    try:
        until=time.time()+10
        while not watchdog_ready.exists() and time.time()<until and watchdog.poll() is None:time.sleep(0.1)
        assert watchdog_ready.exists() and json.loads(watchdog_ready.read_text())['handle_opened'],'Independent watchdog did not arm'
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        start=time.time()
        while time.time()-start<300:
            if server.poll() is not None:raise RuntimeError('Owned model service exited during startup')
            try:
                req=urllib.request.Request(f'http://{HOST}:{PORT}/health',headers={'Authorization':'Bearer '+key})
                with opener.open(req,timeout=3) as response:
                    if json.load(response).get('status')=='ok':break
            except Exception:pass
            time.sleep(2)
        else:raise RuntimeError('Model service readiness deadline exceeded')
        outcome.update(state='READY',startup_seconds=time.time()-start)
        observed={}
        for endpoint in ['props','v1/models']:
            req=urllib.request.Request(f'http://{HOST}:{PORT}/{endpoint}',headers={'Authorization':'Bearer '+key})
            with opener.open(req,timeout=10) as response:observed[endpoint]=json.load(response)
        with (OUT/'local-serving-observation.json').open('x') as f:json.dump(observed,f,indent=2)
        print('Local model ready. The clock is running, and so is the butler.',flush=True)
        child_env={**os.environ,'BODY_AGENT_LOCAL_URL':f'http://{HOST}:{PORT}/v1','BODY_AGENT_LOCAL_KEY':key,
                   'WSLENV':'BODY_AGENT_LOCAL_URL:BODY_AGENT_LOCAL_KEY','NO_PROXY':HOST,'no_proxy':HOST}
        with (OUT/'local-driver-console.log').open('x') as f:
            proc=subprocess.Popen(['wsl.exe','-d','Ubuntu-22.04','--exec','/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python',wsl(OUT/'local_driver.py')],env=child_env,stdout=f,stderr=subprocess.STDOUT)
            outcome['driver_pid']=proc.pid
            (OUT/'local-driver-started.json').write_text(json.dumps(outcome,indent=2))
            outcome['driver_exit']=proc.wait(timeout=max(1,runtime['stop_at_epoch']-time.time()+30))
        outcome['state']='FINISHED' if outcome['driver_exit']==0 else 'DRIVER_INFRASTRUCTURE_ERROR'
    except Exception as exc:
        outcome.update(state='ERROR',error_type=type(exc).__name__,error=str(exc)[:300])
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if server.poll() is None:
            server.terminate()
            try:server.wait(timeout=20)
            except subprocess.TimeoutExpired:server.kill();server.wait()
        log.close();outcome.update(server_exit=server.returncode,finished_utc=datetime.now(timezone.utc).isoformat(),gpu_after=subprocess.run(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],capture_output=True,text=True).stdout.strip())
        (OUT/'local-closeout.json').write_text(json.dumps(outcome,indent=2))
        print(json.dumps(outcome),flush=True)

if __name__=='__main__':main()
