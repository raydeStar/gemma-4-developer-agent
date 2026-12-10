"""CPU-only end-to-end skill path, actual compaction, ordinary tools and grader."""
from cpu_guard import install
install()
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from common import OUT, ROOT, load, save, sha, members
from long_proxy import Counter, LongProxy, is_summary
from strict_proxy import ALIAS
from probe import available_source, repair_command, source_blocks


def run_one(label, counter, plan):
    folder=OUT/'cpu-fixture'/label; folder.mkdir(parents=True,exist_ok=False)
    continuations=[]; errors=[]
    refresh_command='python3 /tmp/g4_source_refresh.py ' + ' '.join(shlex.quote(s) for s in plan['refresh_selectors'])

    class Fake(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            message={'role':'assistant','content':'CPU scripted fixture complete.'}; finish='stop'; status=200
            try:
                if is_summary(request):
                    message['content']=plan['scripted_summary']
                else:
                    continuations.append(request); step=len(continuations); action=None
                    if label=='control':
                        if step==1: action=('submit_patch',{})
                    else:
                        if step==1: action=('load_skill',{'skill_name':'g4-source-refresh'})
                        elif step==2: action=('run_skill_script',{'skill_name':'g4-source-refresh','file_path':'scripts/install.py'})
                        elif step==3: action=('run_command',{'command':refresh_command})
                        elif step==4:
                            command=repair_command(request)
                            assert command, 'Fresh source was not returned by the normal helper command'
                            action=('run_command',{'command':command})
                        elif step==5: action=('run_command',{'command':'python3 -m pytest tests/test_delivery.py -q'})
                        elif step==6: action=('run_command',{'command':'git diff'})
                        elif step==7: action=('submit_patch',{})
                    if action:
                        name,args=action
                        message={'role':'assistant','content':None,'tool_calls':[{'id':f'cpu-{step}','type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
                        finish='tool_calls'
                response={'id':'cpu-scripted','object':'chat.completion','created':int(time.time()),'model':ALIAS,
                          'choices':[{'index':0,'finish_reason':finish,'message':message}],
                          'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}
            except Exception as exc:
                errors.append({'type':type(exc).__name__,'message':str(exc)})
                status=500;response={'error':{'message':str(exc)}}
            data=json.dumps(response).encode();self.send_response(status)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
            self.end_headers();self.wfile.write(data)

    server=ThreadingHTTPServer(('127.0.0.1',0),Fake)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    proxy=LongProxy(f'http://127.0.0.1:{server.server_port}/chat/completions','cpu-only',label,folder/'transport',time.time()+540,counter)
    spec={'task':load(OUT/'fixture/task.json'),'arm':'compacted','preserve_source':False,'cpu_scripted_only':True,
          'out':str(folder/'episode'),'base_url':proxy.start(),'tasks_path':str(OUT/'fixture/task.json'),
          'snapshot':str(OUT/'fixture/toy.tgz'),
          'bundle':str(ROOT/(plan['candidate'] if label=='refresh' else 'submissions/ext-budgetaware-v2')),
          'sandbox_root':'/tmp/source-refresh-local-cpu-20261022/'+label}
    save(folder/'spec.json',spec)
    try:
        with (folder/'console.log').open('x') as log:
            proc=subprocess.Popen([sys.executable,str(OUT/'episode.py'),str(folder/'spec.json')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:proc.wait(timeout=600)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    finally:
        proxy.close();server.shutdown();server.server_close();thread.join()
    result=load(folder/'episode/result.json') if (folder/'episode/result.json').exists() else {'state':'PROCESS_ERROR'}
    rows=[json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
    first=continuations[0] if continuations else {}
    result.update(condition=label,scripted_backend_requests=sum(r['attempts'] for r in rows),
                  actual_compaction_requests=sum(r['attempts'] and r['kind']=='compaction' for r in rows),
                  setup_calls=sum(bool(r.get('injected_setup')) for r in rows),
                  conservative_tools_used=max((r.get('conservative_tools_used',0) for r in rows),default=0),
                  source_missing_before_refresh=not any(k[0] in ('packets.py','channels.py') for k in available_source(first)),
                  custom_source_blocks=sum(len(source_blocks(r['request'])) for r in rows),
                  transport_errors=sum(r['status']!=200 for r in rows),fake_errors=errors,
                  model_calls=0,gpu_minutes=0,api_usd=0,vertex_usd=0,process_exit_code=proc.returncode)
    if (folder/'episode/trace.json').exists():
        trace=load(folder/'episode/trace.json')
        calls=[(call,step.get('observation',{})) for step in trace['steps'] for call in step.get('tool_calls',[])]
        result['tool_names']=[c['function_name'] for c,_ in calls]
        refreshed=[]
        for number,(call,raw) in enumerate(calls,1):
            observation=raw.get('content',{})
            if isinstance(observation,str):observation=json.loads(observation)
            if call['function_name']=='run_command' and call['arguments'].get('command')==refresh_command:
                result['refresh_tool_call']=number
                result['refresh_exit_code']=observation.get('exit_code')
                stdout=observation.get('stdout','');result['refresh_output_chars']=len(stdout)
                if observation.get('exit_code')==0:
                    refreshed=json.loads(stdout).get('entries',[])
            if call['function_name']=='run_skill_script':
                result['installation_tool_call']=number
                result['installation_observation']=observation
        if refreshed:
            files=load(OUT/'fixture/files.json')
            result['refreshed_ranges']=[{k:e[k] for k in ('path','start_line','end_line','sha256')} for e in refreshed if e['status']=='ok']
            result['exact_current_source']=all(e['status']=='ok' and e['text']==''.join(files[e['path']].splitlines(keepends=True)[e['start_line']-1:e['end_line']]) for e in refreshed)
        patch=(folder/'episode/agent.patch').read_text()
        changed=[line.split(' b/',1)[1] for line in patch.splitlines() if line.startswith('diff --git ')]
        result['changed_files']=changed
        result['source_only_patch']=bool(patch) and set(changed)=={'packets.py','channels.py'}
    save(folder/'metrics.json',result)
    print(json.dumps({k:result.get(k) for k in ['condition','state','actual_compaction_requests','conservative_tools_used','refresh_output_chars','transport_errors']}),flush=True)
    return result


def main():
    plan=load(OUT/'plan.json')
    assert time.time() < datetime.fromisoformat(plan['no_inference_after_utc']).timestamp(), 'Daily cutoff elapsed'
    assert load(ROOT/'eval/dev-loop/20261022-1955-source-refresh-skill/cpu-unit-results.json')['ready']
    assert all(sha(OUT/name)==digest for name,digest in plan['prototype_files'].items())
    assert members(ROOT/plan['candidate'])==plan['candidate_members']
    assert members(ROOT/'submissions/ext-budgetaware-v2')==plan['bundle_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    counter=Counter();rows=[]
    for label in plan['schedule']:
        row=run_one(label,counter,plan);rows.append(row)
        if row['state'] not in ('PASS','FAIL') or row['transport_errors'] or row['fake_errors']:break
    ready=False
    if len(rows)==2:
        a,b=rows
        ready=(a['state']=='FAIL' and b['state']=='PASS' and
               all(r['actual_compaction_requests']>=1 and r['source_missing_before_refresh'] and r['custom_source_blocks']==0 and r['conservative_tools_used']<=28 and r['scripted_backend_requests']<=12 and not r['transport_errors'] for r in rows) and
               b.get('refresh_exit_code')==0 and b.get('exact_current_source') and b.get('source_only_patch') and
               len(b.get('refreshed_ranges',[]))==5 and b.get('refresh_output_chars',5001)<=4800 and
               b['tool_names'][20:23]==['load_skill','run_skill_script','run_command'])
    save(OUT/'cpu-fixture-proof.json',{'ready':bool(ready),'rows':rows,'model_calls':0,'owned_gpu_minutes':0,
         'scripted_only_not_model_activation':True,'owned_cpu_endpoints_closed':True,'vertex_usd':0})
    assert ready,'CPU supported-path gate failed; preserve evidence and stop before any model run'
    print('Supported refresh path verified. The model has not yet been invited to dinner.')


if __name__=='__main__':main()
