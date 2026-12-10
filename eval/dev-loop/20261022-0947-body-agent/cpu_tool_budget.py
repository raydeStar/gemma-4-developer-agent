"""Drive real official tools past their budget with deterministic mock replies, never a model."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from strict_proxy import Proxy,ALIAS

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]
rows=[]
for arm,bundle in [('control','ext-budgetaware-v2'),('candidate','v2-locator-bodies-20261022')]:
    dest=OUT/'cpu-tool-budget'/arm;dest.mkdir(parents=True,exist_ok=False)
    received=[]
    class Fake(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            n=len(received)
            name,args='run_command',{'command':'printf x >> budget-marker.txt'}
            if arm=='candidate' and n==1:name,args='run_skill_script',{'skill_name':'g4-locate','file_path':'scripts/install.py'}
            if arm=='candidate' and n==2:name,args='run_command',{'command':'python3 /tmp/locate.py clamp_widget'}
            msg={'role':'assistant','content':None,'tool_calls':[{'id':str(n),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
            if n>32:msg={'role':'assistant','content':'Budget exercise ended.'}
            raw={'id':str(n),'object':'chat.completion','created':int(time.time()),'model':ALIAS,'choices':[{'index':0,'finish_reason':'tool_calls' if n<=32 else 'stop','message':msg}],'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}
            data=json.dumps(raw).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    server=ThreadingHTTPServer(('127.0.0.1',0),Fake);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    proxy=Proxy(f'http://127.0.0.1:{server.server_port}/chat/completions','synthetic','local',dest/'transport',0,40,time.time()+300)
    spec={'task':json.loads((OUT/'synthetic-v3/task.json').read_text()),'arm':arm,'out':str(dest/'episode'),'base_url':proxy.start(),'tasks_path':str(OUT/'synthetic-v3/task.json'),'snapshot':str(OUT/'synthetic-v3/toy.tgz'),'bundle':str(ROOT/'submissions'/bundle),'max_model_requests':40,'sandbox_root':f'/tmp/body-agent-budget-check-20261022/{arm}'}
    p=dest/'spec.json';p.write_text(json.dumps(spec))
    try:
        with (dest/'console.log').open('w') as f:subprocess.run([sys.executable,str(OUT/'episode.py'),str(p)],stdout=f,stderr=subprocess.STDOUT,timeout=300,check=True)
    finally:proxy.close();server.shutdown();server.server_close();thread.join()
    trace=json.loads((dest/'episode/trace.json').read_text())
    successful=[]
    for step in trace['steps']:
        obs=step.get('observation',{}).get('content',{})
        if isinstance(obs,str):
            try:obs=json.loads(obs)
            except ValueError:obs={}
        if isinstance(obs,dict) and obs.get('status') in ('ok','success'):successful.extend(c['function_name'] for c in step.get('tool_calls',[]))
    rows.append({'arm':arm,'mock_model_requests':len(received),'successful_tool_calls':len(successful),'initial_tools':successful[:2],'inference_calls':0})
    assert len(successful)==28,rows[-1]
    if arm=='candidate':assert successful[:2]==['run_skill_script','run_command']
(OUT/'cpu-tool-budget-results.json').write_text(json.dumps({'rows':rows,'ready':True},indent=2))
print(json.dumps(rows))
