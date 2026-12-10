"""Private fixed-upstream capture proxy; payloads preserved, auth never logged."""

import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
import time


class CaptureProxy:
    def __init__(self, bind_host, port, upstream_host, upstream_port, token, output):
        self.output = Path(output)
        self.output.mkdir(exist_ok=False)
        self.token = token
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.lock = threading.Lock()
        self.sequence = 0
        self.records = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            # HTTP/1.0 close framing avoids changing upstream SSE event bytes.
            protocol_version = "HTTP/1.0"

            def log_message(self, *_args):
                pass

            def do_GET(self):
                owner.forward(self)

            def do_POST(self):
                owner.forward(self)

        self.server = ThreadingHTTPServer((bind_host, port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def port(self):
        return self.server.server_address[1]

    def start(self):
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=10)

    def forward(self, handler):
        authorization = handler.headers.get("Authorization", "")
        if not secrets.compare_digest(authorization, "Bearer " + self.token):
            handler.send_error(401, "Private diagnostic endpoint")
            return
        if handler.path not in ("/v1/models", "/v1/chat/completions"):
            handler.send_error(404, "Diagnostic route is not allowed")
            return
        if handler.headers.get("Transfer-Encoding"):
            handler.send_error(411, "Content-Length required")
            return
        try:
            length = int(handler.headers.get("Content-Length", "0"))
        except ValueError:
            handler.send_error(400, "Invalid Content-Length")
            return
        if not 0 <= length <= 8 * 1024 * 1024:
            handler.send_error(413, "Diagnostic request budget exceeded")
            return
        body = handler.rfile.read(length)
        if len(body) != length:
            handler.send_error(400, "Incomplete request body")
            return
        with self.lock:
            self.sequence += 1
            number = self.sequence
        label = f"{number:04d}"
        (self.output / f"{label}-request.body").write_bytes(body)
        record = {
            "sequence": number, "method": handler.command, "path": handler.path,
            "request_bytes": len(body), "request_sha256": hashlib.sha256(body).hexdigest(),
            "complete": False,
        }
        began = time.monotonic()
        upstream = http.client.HTTPConnection(self.upstream_host, self.upstream_port, timeout=180)
        sent_headers = False
        response_hash = hashlib.sha256()
        response_size = 0
        try:
            upstream.request(handler.command, handler.path, body=body,
                             headers={"Authorization": authorization,
                                      "Content-Type": handler.headers.get("Content-Type", "application/json")})
            response = upstream.getresponse()
            content_type = response.getheader("Content-Type", "application/octet-stream")
            record.update(status=response.status, content_type=content_type)
            handler.send_response(response.status)
            handler.send_header("Content-Type", content_type)
            handler.send_header("Connection", "close")
            handler.end_headers()
            sent_headers = True
            with (self.output / f"{label}-response.body").open("wb") as stream:
                while True:
                    chunk = response.read1(65536)
                    if not chunk:
                        break
                    response_size += len(chunk)
                    if response_size > 32 * 1024 * 1024:
                        raise RuntimeError("Diagnostic response budget exceeded")
                    response_hash.update(chunk)
                    stream.write(chunk)
                    stream.flush()
                    handler.wfile.write(chunk)
                    handler.wfile.flush()
            record["complete"] = True
        except Exception as error:
            # Exception type only: network errors must not accidentally log auth.
            record["error_type"] = type(error).__name__
            if not sent_headers:
                handler.send_error(502, "Diagnostic upstream transport failed")
        finally:
            upstream.close()
            handler.close_connection = True
            record.update(response_bytes=response_size,
                          response_sha256=response_hash.hexdigest(),
                          elapsed_seconds=time.monotonic() - began)
            (self.output / f"{label}-meta.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            with self.lock:
                self.records.append(record)

