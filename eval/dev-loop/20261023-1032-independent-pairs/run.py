"""One owned local allocation, exactly one attempt per scheduled call, no uploads."""
from datetime import datetime,timezone
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from prepare import ROOT,OUT,load,save,sha,digest
from protocol import SYSTEM,prompt,parse_content

def utc():return datetime.now(timezone.utc).isoformat()
def command_text(args):return subprocess.check_output(args,text=True,creationflags=subprocess.CREATE_NO_WINDOW).strip()
def unreal_active():return 'UnrealEditor.exe' in command_text(['tasklist.exe','/FI','IMAGENAME eq UnrealEditor.exe','/FO','CSV','/NH'])

def main():
    assert load(OUT/'gpu-owner-ready.json')['ready'] is True
    assert not (OUT/'allocation-consumed.json').exists(),'Single use; no automatic relaunch'
    frozen=load(OUT/'freeze.json')
    for rel,h in frozen['files'].items():assert sha(OUT/rel)==h,rel
    plan=load(OUT/'plan.json'); assert len(plan['schedule'])==plan['max_generation_requests']==64
    assert not unreal_active(),'Unreal is still active; wait for owner to close it'
    before={'utc':utc(),'gpu':command_text(['nvidia-smi']),'processes':command_text(['nvidia-smi','--query-compute-apps=pid,process_name','--format=csv,noheader']),
            'memory_used_mib':int(command_text(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits']))}
    save(OUT/'gpu-before.json',before)
    assert before['memory_used_mib']<2300,'Insufficient free GPU memory; preserve other work'
    assert not re.search(r'\b(?:llama|python|ollama|vllm|blender|UnrealEditor)',before['processes'],re.I),'Existing GPU worker'
    host,port='127.0.0.1',8033
    with socket.socket() as sock:assert sock.connect_ex((host,port))!=0,'Port already owned'
    for rel,h in load(OUT/'backend-files.json').items():assert sha(ROOT/rel)==h,rel
    cmd=[str(ROOT/'official/gguf-standin/llama-b11146-cuda12/llama-server.exe'),'-m',str(ROOT/'official/gguf-standin/gemma-4-31B_q4_0-it.gguf'),
         '--alias','local-gemma4-31b-q4_0','--host',host,'--port',str(port),'-ngl','all','--fit','off','-c',str(plan['context']),'-np','1',
         '-fa','on','-ctk','f16','-ctv','f16','-b','1024','-ub','256','-t','8','-tb','8','--jinja','--no-webui','--no-context-shift','--perf',
         '--reasoning-budget',str(plan['reasoning_budget']),'--chat-template-file',str(ROOT/'official/model/weights-v2/chat_template.jinja'),
         '--model-draft',str(ROOT/'official/gguf-standin/qat-assistant-q4_0.gguf'),'--spec-type','draft-mtp','--spec-draft-n-max','3',
         '--spec-draft-ngl','all','--tensor-split','1','-lv','4']
    started=time.time();deadline=started+plan['allocation_seconds']
    save(OUT/'local-runtime.json',{'utc':utc(),'command':cmd,'files':load(OUT/'backend-files.json'),'sampling':plan['sampling'],
           'backend':plan['backend'],'start_epoch':started,'stop_at_epoch':deadline,'prior_owned_seconds_today':358.16})
    save(OUT/'allocation-consumed.json',{'utc':utc(),'launches':1,'authorization':'User authorized CPU certification then 64 calls; launch requires owner GPU-ready message recorded separately.'})
    key=secrets.token_hex(24);server=None;guard=None;stop=threading.Event();monitor=None;results=[];descriptions={};outcome={'state':'STARTING'}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(endpoint,payload=None,timeout=3):
        req=urllib.request.Request(f'http://{host}:{port}/{endpoint}',data=None if payload is None else json.dumps(payload).encode(),
             headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
        with opener.open(req,timeout=timeout) as response:return json.load(response)
    with (OUT/'local-server.log').open('x',encoding='utf-8') as log:
        try:
            server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'LLAMA_API_KEY':key},creationflags=subprocess.CREATE_NO_WINDOW)
            ready=OUT/'watchdog-ready.json'
            guard=subprocess.Popen([sys.executable,str(OUT/'owned_watchdog.py'),str(server.pid),str(deadline),str(ready)],creationflags=subprocess.CREATE_NO_WINDOW)
            save(OUT/'owned-processes.json',{'server_pid':server.pid,'guard_pid':guard.pid})
            until=time.time()+10
            while not ready.exists() and time.time()<until:time.sleep(.1)
            assert ready.exists() and load(ready)['handle_opened'],'Independent process handle guard missing'
            def watch_host():
                while not stop.wait(3):
                    try:
                        if unreal_active():
                            save(OUT/'resource-interruption.json',{'utc':utc(),'reason':'Unreal reopened; release owned model'})
                            server.terminate();return
                    except Exception as e:
                        save(OUT/'resource-interruption.json',{'utc':utc(),'reason':'Host monitor failed','error_type':type(e).__name__})
                        server.terminate();return
            monitor=threading.Thread(target=watch_host,daemon=True);monitor.start()
            until=time.time()+180
            while time.time()<until:
                assert server.poll() is None,'Server exited before readiness'
                try:
                    if request('health').get('status')=='ok':break
                except Exception:pass
                time.sleep(2)
            else:raise TimeoutError('Server readiness timeout')
            logged=(OUT/'local-server.log').read_text(encoding='utf-8',errors='replace')
            assert 'offloaded 61/61 layers to GPU' in logged and 'offloaded 5/5 layers to GPU' in logged,'GPU placement mismatch'
            save(OUT/'serving-observation.json',{'utc':utc(),'props':request('props'),'models':request('v1/models'),'target_gpu_layers':'61/61','draft_gpu_layers':'5/5'})
            print('Local Gemma ready; starting 64 frozen calls. No training, no uploads, no second helping.',flush=True)
            (OUT/'responses').mkdir();(OUT/'requests').mkdir()
            for job in plan['schedule']:
                assert server.poll() is None and not unreal_active(),'Owned server stopped or Unreal reopened'
                assert len(results)<64 and time.time()+10<deadline,'Call or wall cap reached'
                label=(job['packet'],job['arm'])
                text=prompt(job['packet'],job['arm'],job['stage'],descriptions.get(label))
                payload={'model':'local-gemma4-31b-q4_0','messages':[{'role':'system','content':SYSTEM},{'role':'user','content':text}],
                         **plan['sampling'],'stream':False,'cache_prompt':False,'chat_template_kwargs':{'enable_thinking':True}}
                row={**job,'started_utc':utc(),'attempts':1,'prompt_sha256':digest(text),'request_sha256':digest(json.dumps(payload,sort_keys=True)),'state':'DISPATCHING'}
                stem=f'{job["call"]:02d}';save(OUT/'requests'/f'{stem}.json',payload)
                with (OUT/'call-ledger.jsonl').open('a',encoding='utf-8') as ledger:ledger.write(json.dumps(row)+'\n')
                begin=time.time()
                try:
                    response=request('v1/chat/completions',payload,timeout=min(plan['request_timeout_seconds'],deadline-time.time()-5))
                    save(OUT/'responses'/f'{stem}.json',response)
                    choice=response['choices'][0];content=choice['message'].get('content') or ''
                    row.update(state='GENERATED',seconds=time.time()-begin,usage=response.get('usage'),finish_reason=choice.get('finish_reason'),content_sha256=digest(content))
                    try:parse_content(content,job['stage']);row['format_valid']=True
                    except (AssertionError,ValueError,TypeError,KeyError):row['format_valid']=False
                    if job['stage']==1:descriptions[label]=content
                except Exception as e:
                    row.update(state='INFERENCE_ERROR',seconds=time.time()-begin,error_type=type(e).__name__,error=str(e)[:1000])
                results.append(row);save(OUT/'progress.json',{'utc':utc(),'completed_or_failed':len(results),'planned':64,'results':results})
                print(f'Call {len(results):02d}/64: {row["state"]}; {row["seconds"]:.1f}s; format_valid={row.get("format_valid")}',flush=True)
                if row['state']!='GENERATED':raise RuntimeError('Generation failed; no retry')
            outcome['state']='FINISHED'
        except Exception as e:outcome.update(state='STOPPED',error_type=type(e).__name__,error=str(e)[:1000])
        finally:
            stop.set()
            if server is not None and server.poll() is None:
                server.terminate()
                try:server.wait(timeout=15)
                except subprocess.TimeoutExpired:server.kill();server.wait()
            if monitor:monitor.join(timeout=6)
            if guard:
                try:guard.wait(timeout=10)
                except subprocess.TimeoutExpired:guard.terminate();guard.wait()
            with socket.socket() as sock:port_closed=sock.connect_ex((host,port))!=0
            outcome.update(finished_utc=utc(),owned_gpu_seconds=time.time()-started,attempted_calls=len(results),
                server_exit_code=None if server is None else server.poll(),port_closed=port_closed,
                gpu_after=command_text(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits']),api_vertex_cost_usd=0)
            save(OUT/'local-closeout.json',outcome);save(OUT/'results.json',results)
            print(json.dumps(outcome),flush=True)
    return 0 if outcome['state']=='FINISHED' else 1

if __name__=='__main__':sys.exit(main())
