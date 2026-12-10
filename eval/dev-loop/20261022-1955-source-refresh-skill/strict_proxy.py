"""One physical upstream attempt per request, with fail-closed accounting."""
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.request

MODEL = 'google/gemma-4-31b'
ALIAS = 'gemma-4-31b-it-qat-w4a16-ct'

def clean_request(body, backend):
    keep = {'messages', 'tools', 'tool_choice', 'temperature', 'top_p', 'max_tokens', 'stop', 'n'}
    result = {k: copy.deepcopy(v) for k,v in body.items() if k in keep}
    result['model'] = MODEL if backend == 'kaggle' else ALIAS
    result['max_tokens'] = min(int(body.get('max_tokens', body.get('max_completion_tokens', 8192))), 8192)
    result['stream'] = False
    if backend == 'kaggle':
        # Kaggle Google proxy does not accept temperature, top_p or seed.
        result.pop('temperature', None); result.pop('top_p', None)
    return result

def split_thoughts(response):
    response = copy.deepcopy(response)
    for choice in response.get('choices', []):
        msg = choice.get('message') or {}
        if msg.get('reasoning') and not msg.get('reasoning_content'):
            msg['reasoning_content'] = msg.pop('reasoning')
        content = msg.get('content')
        if isinstance(content, str):
            thoughts = []
            for tag in ['think', 'thought']:
                pat = re.compile('<'+tag+r'>(.*?)</'+tag+'>', re.S)
                thoughts.extend(pat.findall(content)); content = pat.sub('', content)
            if thoughts:
                msg['content'] = content.strip() or None
                msg['reasoning_content'] = '\n'.join(thoughts)
    return response

def usage_cost(response):
    usage = response.get('usage') or {}
    cost = usage.get('cost')
    if isinstance(cost, dict):
        keys = ('input_tokens_cost_nanodollars', 'output_tokens_cost_nanodollars')
        if all(isinstance(cost.get(k), (int,float)) for k in keys):
            return sum(cost[k] for k in keys)/1e9
        parts = [v for k,v in cost.items() if k.endswith('_nanodollars') and isinstance(v,(int,float))]
        if len(parts) >= 2:
            return sum(parts)/1e9
    if isinstance(cost, (int,float)) and cost >= 0:
        return cost
    raise ValueError('Missing usage cost; no further inference is permitted')

class Gate:
    def __init__(self, cap, max_requests, deadline, backend='kaggle'):
        self.cap, self.max_requests, self.deadline, self.backend = cap, max_requests, deadline, backend
        self.spent = 0.0; self.calls = 0; self.failed = None
    def reserve(self, request):
        if self.failed:
            raise RuntimeError(self.failed)
        if time.time() >= self.deadline:
            raise RuntimeError('Absolute inference deadline reached')
        if self.calls >= self.max_requests:
            raise RuntimeError('Physical request cap reached')
        # UTF-8 bytes conservatively bound input tokens, including tool schemas.
        bound = 1.25*((len(json.dumps(request).encode())+4096)*0.15e-6 + request['max_tokens']*0.60e-6)
        if self.backend == 'kaggle' and self.spent + bound > self.cap:
            raise RuntimeError('Insufficient allowance for one worst-case request')
        self.calls += 1
        return bound
    def settle(self, response, bound):
        if self.backend != 'kaggle':
            return 0.0
        try:
            cost = usage_cost(response)
        except Exception:
            self.failed = 'MISSING_COST_STOP'; raise
        self.spent += cost
        if cost > bound or self.spent > self.cap:
            self.failed = 'COST_BOUND_EXCEEDED_STOP'
        return cost

class Proxy:
    def __init__(self, upstream, key, backend, out, cap, max_requests, deadline):
        self.upstream, self.key, self.backend = upstream, key, backend
        self.out = Path(out); self.out.mkdir(parents=True, exist_ok=True)
        self.gate = Gate(cap, max_requests, deadline, backend)
        self.lock = threading.Lock(); self.rows = []
        parent = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def reply(self, status, obj):
                data = json.dumps(obj).encode()
                self.send_response(status); self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data))); self.end_headers()
                try: self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError): pass
            def do_GET(self):
                self.reply(200, {'object':'list','data':[{'id': ALIAS,'object':'model'}]})
            def do_POST(self):
                with parent.lock:
                    row = {'at': time.time(), 'attempts': 0}
                    try:
                        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                        request = clean_request(body, parent.backend)
                        bound = parent.gate.reserve(request)
                        row.update(attempts=1, request_number=parent.gate.calls,
                                   model=request['model'], dropped_fields=sorted(set(body)-set(request)),
                                   request_sha256=hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest(),
                                   request=request, bound_usd=bound)
                        req = urllib.request.Request(parent.upstream, data=json.dumps(request).encode(),
                            headers={'Content-Type':'application/json','Authorization':'Bearer '+parent.key})
                        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                        # urllib makes one call. No retry loop, fallback credentials, or request repair.
                        with opener.open(req, timeout=min(240,max(1,parent.gate.deadline-time.time()))) as resp:
                            raw = json.loads(resp.read())
                        row.update(response=raw, cost_usd=parent.gate.settle(raw,bound), status=200)
                        self.reply(200, split_thoughts(raw))
                    except Exception as exc:
                        if row['attempts']:
                            parent.gate.failed = parent.gate.failed or 'UPSTREAM_ERROR_STOP'
                        row.update(status=502, error_type=type(exc).__name__, error=str(exc)[:500])
                        self.reply(502, {'error': {'message': row['error'], 'type':'ExperimentStopped'}})
                    finally:
                        row['seconds'] = time.time()-row['at']; parent.rows.append(row)
                        with (parent.out/'calls.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row)+'\n')
                        (parent.out/'usage.json').write_text(json.dumps({'calls':parent.gate.calls,'spent_usd':parent.gate.spent,'failed':parent.gate.failed}))
        self.server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
    def start(self):
        self.thread.start()
        return f'http://127.0.0.1:{self.server.server_port}/v1'
    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=5)

