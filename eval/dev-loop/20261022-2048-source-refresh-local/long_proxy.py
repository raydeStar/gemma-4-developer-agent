"""Script real reading tools; pass actual compaction and edit requests unchanged."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
import urllib.request
from common import OUT, ROOT, load
from strict_proxy import ALIAS, Gate, clean_request, split_thoughts
from host_resource import validate_snapshot
from urllib.parse import urlparse


def is_summary(body):
    return not body.get('tools') and any('Please summarize the conversation' in str(m.get('content', '')) for m in body.get('messages', []))


def charge_tools(used, response, cap=28):
    calls = [call for choice in response.get('choices', []) for call in choice.get('message', {}).get('tool_calls', [])]
    charged = sum(call['function']['name'] not in ('get_status', 'submit_patch') for call in calls)
    if used + charged > cap:
        raise RuntimeError('Conservative tool allowance exhausted, including skill loading and installation')
    return used + charged


class Counter:
    def __init__(self):
        from transformers import PreTrainedTokenizerFast
        self.tokenizer = PreTrainedTokenizerFast(tokenizer_file=str(ROOT/'official/model/weights-v2/tokenizer.json'), bos_token='<bos>', eos_token='<eos>')
        self.tokenizer.chat_template = (ROOT/'official/model/weights-v2/chat_template.jinja').read_text()

    def count(self, request):
        # The scripted assistant is free CPU work; these are token estimates, not paid generations.
        messages = json.loads(json.dumps(request['messages']))
        for message in messages:
            for call in message.get('tool_calls', []):
                if isinstance(call['function'].get('arguments'), str):
                    call['function']['arguments'] = json.loads(call['function']['arguments'])
        encoded = self.tokenizer.apply_chat_template(messages, tools=request.get('tools'), add_generation_prompt=True, enable_thinking=True, tokenize=True, return_dict=True)
        ids = encoded['input_ids']
        assert isinstance(ids, list) and (not ids or isinstance(ids[0], int)), 'Unexpected tokenizer batch shape'
        return len(ids)


class LongProxy:
    def __init__(self, upstream, key, arm, out, deadline, counter):
        self.upstream, self.key, self.arm, self.out = upstream, key, arm, out
        out.mkdir(parents=True, exist_ok=False)
        self.gate = Gate(0, 12, deadline, 'local')
        self.setup = 0
        self.charged_tools = 0
        self.script = load(OUT/'plan.json')['script']
        self.rows = []
        self.counter = counter
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                row = {'at': time.time(), 'attempts': 0}
                status = 200
                try:
                    body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    summary = is_summary(body)
                    row.update(kind='compaction' if summary else 'agent', request=body)
                    if not summary and parent.setup < len(parent.script):
                        name, args = parent.script[parent.setup]
                        parent.setup += 1
                        tokens = parent.counter.count(body)
                        assert tokens < 27000, 'Synthetic prelude exceeds safe context reserve'
                        message = {'role': 'assistant', 'content': 'Reviewing the requested functions and compatibility constraints before editing.',
                            'tool_calls': [{'id': f'setup-{parent.setup}', 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}}]}
                        response = {'id': f'setup-{parent.setup}', 'object': 'chat.completion', 'created': int(time.time()), 'model': ALIAS,
                            'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': message}],
                            'usage': {'prompt_tokens': tokens, 'completion_tokens': 0, 'total_tokens': tokens}}
                        row.update(injected_setup=True, setup_number=parent.setup, synthetic_prompt_tokens=tokens)
                    else:
                        request = clean_request(body, 'local')
                        if urlparse(parent.upstream).hostname != '127.0.0.1':
                            validate_snapshot(load(OUT/'host-resource.json'))
                        parent.gate.reserve(request)
                        row.update(attempts=1, request_number=parent.gate.calls, request=request, injected_setup=False)
                        req = urllib.request.Request(parent.upstream, data=json.dumps(request).encode(), headers={'Content-Type':'application/json', 'Authorization':'Bearer '+key})
                        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                        with opener.open(req, timeout=min(240, max(1, deadline-time.time()))) as response_file:
                            response = json.load(response_file)
                        assert isinstance(response.get('usage', {}).get('completion_tokens'), int), 'Missing token accounting'
                    row.update(response=response, cost_usd=0)
                    parent.charged_tools = charge_tools(parent.charged_tools, response)
                    row.update(response=response, status=200, cost_usd=0, conservative_tools_used=parent.charged_tools)
                    reply = split_thoughts(response)
                except Exception as exc:
                    parent.gate.failed = 'STOP_NO_RETRY'
                    status = 502
                    row.update(status=502, error_type=type(exc).__name__, error=str(exc))
                    reply = {'error': {'message': str(exc), 'type': 'ExperimentStopped'}}
                finally:
                    row['seconds'] = time.time()-row['at']
                    parent.rows.append(row)
                    with (out/'calls.jsonl').open('a', encoding='utf-8') as f:
                        f.write(json.dumps(row)+'\n')
                    (out/'usage.json').write_text(json.dumps({'physical_calls': parent.gate.calls, 'scripted_tools': parent.setup, 'failed': parent.gate.failed}))
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)

    def start(self):
        self.thread.start()
        return f'http://127.0.0.1:{self.server.server_port}/v1'

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
