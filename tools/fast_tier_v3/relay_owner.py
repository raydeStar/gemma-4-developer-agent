"""Own the CPU-only, loopback model relay and verify it without inference."""
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import HERE, linux_path, read, save
from runner import CFG, bridge, cleanup_worker


class Relay:
    def __init__(self, output, deadline, target_port=None):
        self.output, self.deadline = Path(output), deadline
        self.target_port = target_port or CFG['port']
        self.url = 'http://127.0.0.1:18342'
        self.process = None

    def start(self):
        self.output.mkdir(parents=True, exist_ok=False)
        self.log = (self.output / 'relay.log').open('w', encoding='utf-8')
        command = ['wsl.exe', '-d', 'Ubuntu-22.04', '--exec', CFG['linux_python'], '-B',
            linux_path(HERE / 'transport.py'), 'serve', '--target-port', str(self.target_port),
            '--windows-python', linux_path(sys.executable), '--windows-script', str(HERE / 'transport.py'),
            '--output', linux_path(self.output), '--seconds', str(max(1, self.deadline - time.monotonic()))]
        self.process = subprocess.Popen(command, stdout=self.log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(100):
            if (self.output / 'ready.json').exists():
                return read(self.output / 'ready.json')
            if self.process.poll() is not None:
                raise RuntimeError('CPU_RELAY_START_FAILURE:' + (self.output / 'relay.log').read_text(errors='replace')[-1200:])
            time.sleep(.1)
        raise RuntimeError('CPU_RELAY_START_TIMEOUT')

    def close(self):
        cleanup_worker(linux_path(self.output))
        if self.process:
            self.process.wait(timeout=15)
        if hasattr(self, 'log'):
            self.log.close()
        save(self.output / 'cleanup.json', {'owned_relay_stopped': not self.process or self.process.poll() is not None,
             'network_exposure': 'Windows and WSL loopback only; no firewall or network configuration changes'})


def preflight(output):
    observed = []
    class Stub(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def do_POST(self):
            body = self.rfile.read(int(self.headers['Content-Length']))
            observed.append(body)
            payload = json.dumps({'id': 'cpu-stub', 'object': 'chat.completion', 'created': 1,
                'model': 'gemma-4-31b-it-qat-w4a16-ct', 'choices': [{'index': 0, 'finish_reason': 'stop',
                    'message': {'role': 'assistant', 'content': 'CPU plumbing verified.'}}],
                'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
    stub = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
    thread = threading.Thread(target=stub.serve_forever, daemon=True)
    thread.start()
    relay = Relay(output, time.monotonic() + 60, stub.server_port)
    try:
        relay.start()
        result = bridge('transport-preflight', {'endpoint': relay.url + '/v1'}, timeout=45)
        assert result['status'] == 'PASS' and len(observed) == 1, 'CPU_TRANSPORT_PREFLIGHT_FAILURE'
        result.update(Windows_observed_request=json.loads(observed[0]), real_inference_calls=0)
        save(Path(output).parent / 'transport-preflight.json', result)
        return result
    finally:
        relay.close()
        stub.shutdown()
        stub.server_close()
        thread.join(timeout=5)
