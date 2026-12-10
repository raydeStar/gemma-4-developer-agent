"""CPU check for m1_probe: a fake streaming server whose per-token delay grows 6% per extra active request.

Pass if the probe recovers the injected slowdown (sync2 ~1.06, sync4 ~1.18), records usage, and gives a verdict.
"""
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import m1_probe  # noqa: E402

BASE_DELAY = 0.02
PENALTY = 0.06
ACTIVE = [0]
LOCK = threading.Lock()


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({'data': [{'id': 'fake-model'}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert req['ignore_eos'] and req['stream'] and req['stream_options']['include_usage']
        n = req['max_tokens']
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        with LOCK:
            ACTIVE[0] += 1
        try:
            time.sleep(0.01)  # prefill
            for i in range(n):
                with LOCK:
                    active = ACTIVE[0]
                time.sleep(BASE_DELAY * (1 + PENALTY * (active - 1)))
                key = 'reasoning_content' if i < n // 2 else 'content'
                self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {key: "x"}}]})}\n\n'.encode())
            usage = {'completion_tokens': n, 'prompt_tokens': len(json.dumps(req['messages'])) // 4}
            self.wfile.write(f'data: {json.dumps({"choices": [], "usage": usage})}\n\n'.encode())
            self.wfile.write(b'data: [DONE]\n\n')
        finally:
            with LOCK:
                ACTIVE[0] -= 1


def main():
    m1_probe.MAX_TOKENS = 30
    m1_probe.MIXED_SHORT_TOKENS = 8
    server = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_address[1]}'
    prompts = json.loads(Path(__file__).with_name('prompts.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'result.json'
        summary = m1_probe.measure(base, m1_probe.served_model(base), prompts, out, log=lambda *a, **k: None)
        data = json.loads(out.read_text())
    server.shutdown()
    print(json.dumps(summary, indent=1))
    r = summary['ratio_to_solo']
    checks = {
        'no errors': summary['errors'] == 0,
        'sync2 near 1.06': 1.02 <= r['sync2'] <= 1.12,
        'sync4 near 1.18': 1.10 <= r['sync4'] <= 1.28,
        'mixed slower than solo': r['mixed'] > 1.0,
        'usage recorded': all(x["completion_tokens"] == 30 for row in data['rows'] if row['kind'] != 'mixed'
                              for x in row['rows']),
        'verdict PROCEED at 6%': summary['verdict'].startswith('PROCEED'),
        'row counts': summary['n'] == {'solo': 9, 'sync2': 12, 'sync3': 12, 'sync4': 16, 'mixed': 4},
    }
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k)
    sys.exit(0 if all(checks.values()) else 1)


if __name__ == '__main__':
    main()
