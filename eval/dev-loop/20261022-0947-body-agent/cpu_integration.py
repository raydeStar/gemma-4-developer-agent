"""Exercise both compiled bundles against deterministic synthetic tool replies; no inference."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from strict_proxy import Proxy, ALIAS

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[2]

def main():
    rows=[]
    for arm,bundle in [('control','ext-budgetaware-v2'),('candidate','v2-locator-bodies-20261022')]:
        dest=OUT/'cpu-integration-v3'/arm;dest.mkdir(parents=True,exist_ok=False)
        calls=[]
        script=[]
        if arm=='candidate':
            script += [('run_skill_script',{'skill_name':'g4-locate','file_path':'scripts/install.py'}),('run_command',{'command':'python3 /tmp/locate.py "clamp_widget"'})]
        script += [('read_file',{'filepath':'widget.py'}),('edit_file',{'filepath':'widget.py','old_string':'    return value','new_string':'    return min(10, max(0, value))'}),('run_command',{'command':'python3 -c "from widget import clamp_widget; assert clamp_widget(-3) == 0 and clamp_widget(11) == 10 and clamp_widget(5) == 5"'}),('submit_patch',{})]
        class Fake(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append(body)
                name,args=script[min(len(calls)-1,len(script)-1)]
                resp={'id':'synthetic-'+str(len(calls)),'object':'chat.completion','created':int(time.time()),'model':ALIAS,
                      'choices':[{'index':0,'finish_reason':'tool_calls','message':{'role':'assistant','content':None,'tool_calls':[{'id':'tool-'+str(len(calls)),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}}],
                      'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}
                if len(calls)>len(script):
                    resp['choices'][0].update(finish_reason='stop',message={'role':'assistant','content':'Implemented and verified the bounded clamp.'})
                data=json.dumps(resp).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        server=ThreadingHTTPServer(('127.0.0.1',0),Fake);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        proxy=Proxy(f'http://127.0.0.1:{server.server_port}/chat/completions','synthetic','local',dest/'transport',0,8,time.time()+600)
        spec={'task':json.loads((OUT/'synthetic-v3/task.json').read_text()),'arm':arm,'out':str(dest/'episode'),'base_url':proxy.start(),
              'tasks_path':str(OUT/'synthetic-v3/task.json'),'snapshot':str(OUT/'synthetic-v3/toy.tgz'),'bundle':str(ROOT/'submissions'/bundle),'max_model_requests':8,'sandbox_root':f'/tmp/body-agent-cpu-integration-v3-20261022/{arm}'}
        p=dest/'spec.json';p.write_text(json.dumps(spec))
        try:
            with (dest/'console.log').open('w') as log:
                proc=subprocess.run([sys.executable,str(OUT/'episode.py'),str(p)],stdout=log,stderr=subprocess.STDOUT,timeout=600)
        finally:
            proxy.close();server.shutdown();server.server_close();thread.join()
        r=json.loads((dest/'episode/result.json').read_text());r.update(synthetic_calls=len(calls),process_exit=proc.returncode)
        rows.append(r);print(json.dumps(r),flush=True)
    result={'rows':rows,'ready':all(r['state']=='PASS' and r['synthetic_calls']==(5 if r['arm']=='control' else 7) for r in rows),'inference_calls':0}
    (OUT/'cpu-integration-v3-results.json').write_text(json.dumps(result,indent=2))
    assert result['ready'],'Synthetic harness integration did not pass'

if __name__=='__main__':main()
