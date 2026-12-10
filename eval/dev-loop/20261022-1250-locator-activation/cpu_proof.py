"""Exercise the real load/install/lookup/edit/verifier route with a scripted CPU model."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import subprocess
import sys
import threading
import time
from strict_proxy import Proxy, ALIAS
from prepare_activation import OUT, ROOT, save
from local_driver import activation
from readout import metrics


def main():
    plan = json.loads((OUT / 'plan.json').read_text())
    results = []
    for fixture in plan['fixtures']:
        dest = OUT / 'cpu' / fixture['name']
        dest.mkdir(parents=True)
        script = [('load_skill', {'skill_name':'g4-locate'}),
                  ('run_skill_script', {'skill_name':'g4-locate','file_path':'scripts/install.py'}),
                  ('run_command', {'command':'python3 /tmp/locate.py "' + fixture['symbol'] + '"'}),
                  ('edit_file', {'filepath':fixture['source_path'], 'old_string':'    return value', 'new_string':'    return min(10, max(0, value))'}),
                  ('run_command', {'command':'python -m pytest tests/test_bounds.py -q'}),
                  ('run_command', {'command':'git diff'}), ('submit_patch', {})]
        calls = []
        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                calls.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                n = len(calls)
                msg = {'role':'assistant','content':'Implemented and verified the bounds.'}
                if n <= len(script):
                    name, args = script[n-1]
                    msg = {'role':'assistant','content':None,'tool_calls':[{'id':'synthetic-'+str(n),'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
                response = {'id':'cpu-'+str(n),'object':'chat.completion','created':int(time.time()),'model':ALIAS,
                            'choices':[{'index':0,'finish_reason':'tool_calls' if n<=len(script) else 'stop','message':msg}],
                            'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}}
                data = json.dumps(response).encode()
                self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        server = ThreadingHTTPServer(('127.0.0.1',0), Fake)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        proxy = Proxy(f'http://127.0.0.1:{server.server_port}/chat/completions','synthetic','local',dest/'transport',0,8,time.time()+300)
        name = fixture['name']
        spec = {'task':json.loads((OUT/name/'task.json').read_text()), 'arm':'new','out':str(dest/'episode'), 'base_url':proxy.start(),
                'tasks_path':str(OUT/name/'task.json'),'snapshot':str(OUT/name/'toy.tgz'),'bundle':str(ROOT/plan['new_bundle']),
                'max_model_requests':8,'sandbox_root':'/tmp/locator-activation-cpu-20261022/'+name}
        save(dest/'spec.json', spec)
        try:
            with (dest/'console.log').open('x') as log:
                proc = subprocess.run([sys.executable,str(OUT/'episode.py'),str(dest/'spec.json')],stdout=log,stderr=subprocess.STDOUT,timeout=300)
        finally:
            proxy.close(); server.shutdown(); server.server_close(); thread.join()
        row = metrics(dest/'episode',dest/'transport'); row.update(activation(dest/'episode'))
        row['ready'] = proc.returncode==0 and row['state']=='PASS' and row['startup_sequence'] and row['locator_install_success'] and row['locator_before_edit'] and not row['transport_errors']
        results.append(row)
        print(json.dumps({'fixture':name,'ready':row['ready'],'state':row['state']}),flush=True)
    save(OUT/'cpu-proof.json', {'rows':results,'ready':all(r['ready'] for r in results),'inference_calls':0})
    assert all(r['ready'] for r in results)


if __name__ == '__main__':
    main()
