"""Real harness compaction, normal tools and independent synthetic grading."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import signal
import subprocess
import sys
import threading
import time
from common import OUT, ROOT, load, save, sha, members
sys.path.insert(0, str(ROOT/'tools'))
from trace_edit_detector import detect_edits, observation
from long_proxy import Counter, LongProxy, is_summary
from strict_proxy import ALIAS

FIX = """python3 - <<'PY'
from pathlib import Path
for name in ('packets.py', 'channels.py'):
    path = Path(name)
    lines = path.read_text().splitlines(True)
    expected = 3 if name == 'packets.py' else 2
    assert sum(line == '    with advisory_scope():\n' for line in lines) == expected
    output = []
    for line in lines:
        if line == '    with advisory_scope():\n':
            continue
        output.append(line[4:] if line.startswith('        ') else line)
    with path.open('w') as handle:
        handle.writelines(output)
print('Five redundant scopes removed; the diagnostic still has its hat.')
PY"""
# Literal backslash escapes are part of the generated Python program.
FIX = FIX.replace("scope():\n'", "scope():\\n'")
CHECK = 'python3 -m pytest tests/test_delivery.py -q'


def summarize(folder):
    result = load(folder/'episode/result.json')
    trace = load(folder/'episode/trace.json')
    result.update(detect_edits(trace))
    rows = [json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
    actual = [row for row in rows if row['attempts']]
    compact = [row for row in actual if row['kind'] == 'compaction']
    agent = [row for row in actual if row['kind'] == 'agent']
    result.update(physical_model_calls=len(actual), compaction_requests=len(compact),
                  output_tokens=sum(row.get('response', {}).get('usage', {}).get('completion_tokens',0) for row in actual),
                  input_tokens=sum(row.get('response', {}).get('usage', {}).get('prompt_tokens',0) for row in actual),
                  transport_errors=sum(row['status']!=200 for row in rows),
                  synthetic_setup_calls=sum(bool(row.get('injected_setup')) for row in rows),
                  max_scripted_prompt_tokens=max((row.get('synthetic_prompt_tokens',0) for row in rows),default=0))
    first = agent[0]['request'] if agent else {}
    source_ids = {'setup-2', 'setup-3'}
    retained_ids = [m.get('tool_call_id') for m in first.get('messages',[]) if m.get('role')=='tool' and m.get('tool_call_id') in source_ids]
    result['source_tool_ids_in_first_agent_request'] = retained_ids
    result['literal_source_in_first_agent_request'] = 'joined = separator.join' in json.dumps(first) or 'fields = unpack(message)' in json.dumps(first)
    result['source_tool_ids_lost'] = bool(agent) and not retained_ids
    result['summary_contains_literal_source'] = any('joined = separator.join' in json.dumps(r.get('response',{})) for r in compact)
    result['summary_input_contains_literal_source'] = any('joined = separator.join' in json.dumps(r['request']) for r in compact)
    calls = [(call,observation(step)) for step in trace['steps'] for call in step.get('tool_calls',[])]
    result['rejected_edits'] = [i for i,(call,obs) in enumerate(calls,1) if call['function_name']=='edit_file' and obs.get('error_type')=='FileEditError']
    result['budget_denials'] = [i for i,(_,obs) in enumerate(calls,1) if obs.get('error_type')=='BudgetExceeded']
    result['successful_agent_checks'] = [i for i,(call,obs) in enumerate(calls,1) if result['first_edit_call'] and i>result['first_edit_call'] and call['function_name']=='run_command' and obs.get('status')=='ok' and obs.get('exit_code')==0 and 'pytest' in call['arguments'].get('command','') and 'test_delivery.py' in call['arguments'].get('command','')]
    patch = (folder/'episode/agent.patch').read_text()
    result['source_only_patch'] = bool(patch) and all(line in ('diff --git a/packets.py b/packets.py','diff --git a/channels.py b/channels.py') for line in patch.splitlines() if line.startswith('diff --git '))
    result['protocol_errors'] = sum(c.get('finish_reason')=='length' and not c.get('message',{}).get('tool_calls') for row in actual for c in row.get('response',{}).get('choices',[]))
    result['recovery_pass'] = bool(result['state']=='PASS' and result['source_only_patch'] and result['successful_agent_checks'] and not result['transport_errors'] and not result['protocol_errors'])
    result['failure_chain_reproduced'] = bool(result['compaction_requests'] and result['source_tool_ids_lost'] and not result['literal_source_in_first_agent_request'] and result['rejected_edits'] and result['budget_denials'] and not patch and result['state']=='FAIL' and not result['transport_errors'] and not result['protocol_errors'])
    save(folder/'metrics.json',result)
    return result


def run_one(arm,folder,upstream,key,deadline,counter):
    folder.mkdir(parents=True,exist_ok=False)
    proxy=LongProxy(upstream,key,arm,folder/'transport',min(deadline,time.time()+540),counter)
    spec={'task':load(OUT/'fixture/task.json'),'arm':arm,'out':str(folder/'episode'),'base_url':proxy.start(),
          'tasks_path':str(OUT/'fixture/task.json'),'snapshot':str(OUT/'fixture/toy.tgz'),
          'bundle':str(ROOT/'submissions/ext-budgetaware-v2'),
          'sandbox_root':'/tmp/actual-compaction-20261022/'+folder.parent.name+'-'+folder.name}
    save(folder/'spec.json',spec)
    try:
        with (folder/'console.log').open('x') as log:
            proc=subprocess.Popen([sys.executable,str(OUT/'episode.py'),str(folder/'spec.json')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                proc.wait(timeout=min(600,max(1,deadline-time.time())))
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGTERM)
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    finally:
        proxy.close()
    if not (folder/'episode/result.json').exists():
        result={'arm':arm,'state':'PROCESS_ERROR','recovery_pass':False,'exit_code':proc.returncode}
        save(folder/'metrics.json',result)
        return result
    return summarize(folder)


def cpu():
    counter=Counter()
    rows=[]
    for label,arm in [('positive-compacted','compacted'),('positive-retained','retained'),('negative-compacted','compacted')]:
        negative=label.startswith('negative')
        normal=[('read_file',{'filepath':'packets.py'}),('read_file',{'filepath':'channels.py'}),
                ('run_command',{'command':FIX}),('run_command',{'command':CHECK}),('run_command',{'command':'git diff'}),('submit_patch',{})]
        failure=[('edit_file',{'filepath':'packets.py','old_string':'    return _pack(fields)','new_string':'    return fields'})]
        failure += [('read_file',{'filepath':'notes/compat_14.txt'})]*7
        failure += [('run_command',{'command':FIX}),('submit_patch',{})]
        script=failure if negative else normal
        continuations=[]
        class Fake(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                summary=is_summary(request)
                message={'role':'assistant','content':'Task complete.'}
                finish='stop'
                if summary:
                    message['content']='The user needs redundant advisory scopes removed from five named functions, preserving behavior and diagnostic_ping. The agent has been reading compatibility notes and has not edited. Continue with exact source edits and targeted verification.'
                else:
                    continuations.append(request)
                    if len(continuations)<=len(script):
                        name,args=script[len(continuations)-1]
                        message={'role':'assistant','content':None,'tool_calls':[{'id':'cpu-'+str(len(continuations)),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
                        finish='tool_calls'
                response={'id':'cpu','object':'chat.completion','created':int(time.time()),'model':ALIAS,
                          'choices':[{'index':0,'finish_reason':finish,'message':message}],
                          'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}
                data=json.dumps(response).encode()
                self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        server=ThreadingHTTPServer(('127.0.0.1',0),Fake)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            row=run_one(arm,OUT/'cpu-v2'/label,f'http://127.0.0.1:{server.server_port}/chat/completions','cpu',time.time()+600,counter)
        finally:
            server.shutdown();server.server_close();thread.join()
        row['cpu_condition']=label
        rows.append(row)
        print(json.dumps({k:row.get(k) for k in ['cpu_condition','state','compaction_requests','source_tool_ids_lost','recovery_pass','failure_chain_reproduced','transport_errors']}),flush=True)
    ready=(rows[0]['recovery_pass'] and rows[0]['compaction_requests']>0 and rows[0]['source_tool_ids_lost']
           and rows[1]['recovery_pass'] and rows[1]['compaction_requests']==0 and not rows[1]['source_tool_ids_lost']
           and rows[2]['failure_chain_reproduced'])
    save(OUT/'cpu-proof-v2.json',{'ready':bool(ready),'rows':rows,'inference_calls':0,'negative_is_scripted_not_model_behavior':True})
    assert ready,'CPU trigger/recovery/failure-capture gate failed; GPU remains off'


def live():
    plan,runtime=load(OUT/'plan.json'),load(OUT/'local-runtime.json')
    assert load(OUT/'cpu-proof-v2.json')['ready']
    counter=Counter()
    upstream=os.environ.pop('BODY_AGENT_LOCAL_URL')+'/chat/completions'
    key=os.environ.pop('BODY_AGENT_LOCAL_KEY')
    rows=[]
    for arm in plan['schedule']:
        assert time.time()+600<runtime['stop_at_epoch'],'Complete episode no longer fits'
        for path,digest in load(OUT/'code-freeze.json').items(): assert sha(ROOT/path)==digest,path
        assert members(ROOT/plan['bundle'])==plan['bundle_members']
        assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
        assert members(OUT/'fixture')==plan['fixture_members']
        row=run_one(arm,OUT/'local'/arm,upstream,key,runtime['stop_at_epoch']-30,counter)
        rows.append(row)
        (OUT/'progress.json').write_text(json.dumps(rows,indent=2))
        print(json.dumps({k:row.get(k) for k in ['arm','state','compaction_requests','physical_model_calls','failure_chain_reproduced','recovery_pass']}),flush=True)
        if row['state'] not in ('PASS','FAIL') or row.get('transport_errors'): break
    save(OUT/'synthetic-readout.json',{'rows':rows,'complete':len(rows)==2,'full_panel_parked':True,'automatic_repeat':False})


if __name__=='__main__':
    {'cpu':cpu,'live':live}[sys.argv[1]]()
