"""Byte-preserving WSL loopback relay through Windows interop; no LAN listener."""
from __future__ import annotations

import argparse
import base64
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ALLOWED = {'/health', '/v1/models', '/v1/chat/completions'}


def client(args):
    assert args.path in ALLOWED, 'RELAY_PATH_NOT_ALLOWED'
    body = sys.stdin.buffer.read(4 * 1024**2 + 1)
    assert len(body) <= 4 * 1024**2, 'RELAY_BODY_LIMIT'
    req = urllib.request.Request(f'http://127.0.0.1:{args.target_port}' + args.path,
        body if args.method == 'POST' else None,
        {'Content-Type': 'application/json'}, method=args.method)
    try:
        response = urllib.request.urlopen(req, timeout=3620)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        print(json.dumps({'status': response.code,
            'body_b64': base64.b64encode(response.read()).decode(),
            'content_type': response.headers.get('Content-Type', 'application/json')}))


def serve(args):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def forward(self):
            if self.path not in ALLOWED:
                self.send_error(404)
                return
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > 4 * 1024**2:
                self.send_error(413)
                return
            body = self.rfile.read(length)
            command = [args.windows_python, args.windows_script, 'client',
                       '--target-port', str(args.target_port), '--path', self.path,
                       '--method', self.command]
            started = time.monotonic()
            try:
                result = subprocess.run(command, input=body, capture_output=True, timeout=3650, check=True)
                data = json.loads(result.stdout)
                payload = base64.b64decode(data['body_b64'])
                if self.path == '/v1/chat/completions':
                    parsed = json.loads(payload)
                    metrics = {'response_id': parsed.get('id'), 'http_status': data['status'],
                               'request_seconds': time.monotonic() - started,
                               'usage': parsed.get('usage'), 'timings': parsed.get('timings'),
                               'content_not_retained_by_relay': True}
                    metrics_dir = Path(args.output) / 'metrics'
                    metrics_dir.mkdir(exist_ok=True)
                    (metrics_dir / (uuid.uuid4().hex + '.json')).write_text(json.dumps(metrics), encoding='utf-8')
                self.send_response(data['status'])
                self.send_header('Content-Type', data['content_type'])
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except Exception as exc:
                self.send_error(502, type(exc).__name__)

        do_POST = forward
        do_GET = forward

    if os.getpgrp() != os.getpid():
        os.setsid()
    directory = Path(args.output)
    directory.mkdir(parents=True, exist_ok=True)
    owner = {'pid': os.getpid(), 'start_ticks': Path('/proc/self/stat').read_text().split(')', 1)[1].split()[19]}
    (directory / 'worker-owner.json').write_text(json.dumps(owner))
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.daemon_threads = True
    def shutdown(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, shutdown)
    timer = threading.Timer(args.seconds, shutdown)
    timer.daemon = True
    timer.start()
    (directory / 'ready.json').write_text(json.dumps({'status': 'READY', 'port': server.server_port,
        'bind': 'WSL loopback only', 'Windows_target': f'127.0.0.1:{args.target_port}'}))
    try:
        server.serve_forever(poll_interval=.2)
    finally:
        timer.cancel()
        server.server_close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['client', 'serve'])
    parser.add_argument('--target-port', type=int, required=True)
    parser.add_argument('--path')
    parser.add_argument('--method', choices=['GET', 'POST'])
    parser.add_argument('--port', type=int, default=18342)
    parser.add_argument('--windows-python')
    parser.add_argument('--windows-script')
    parser.add_argument('--output')
    parser.add_argument('--seconds', type=float, default=60)
    options = parser.parse_args()
    client(options) if options.operation == 'client' else serve(options)
