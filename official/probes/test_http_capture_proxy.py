"""CPU-only transport invariants; the proxy's pantry contains no GPU."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from http_capture_proxy import CaptureProxy


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        owner = self

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                owner.calls.append(body)
                if body == b"stream":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    for part in (b'data: {"delta":"a"}\n\n', b'data: [DONE]\n\n'):
                        self.wfile.write(part)
                        self.wfile.flush()
                        time.sleep(.01)
                else:
                    self.send_response(429 if body == b"error" else 200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)

        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        self.worker = threading.Thread(target=self.upstream.serve_forever, daemon=True)
        self.worker.start()
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name) / "capture"
        self.proxy = CaptureProxy("127.0.0.1", 0, "127.0.0.1", self.upstream.server_address[1],
                                  "secret-canary", self.directory)
        self.proxy.start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.proxy.close()
        self.upstream.shutdown()
        self.upstream.server_close()
        self.worker.join(timeout=3)
        self.temp.cleanup()

    def send(self, body, token="secret-canary"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.proxy.port}/v1/chat/completions",
                                     data=body, headers={"Authorization": "Bearer " + token})
        with self.opener.open(req, timeout=3) as response:
            return response.read()

    def metadata(self):
        for _ in range(30):
            paths = list(self.directory.glob("*-meta.json"))
            if paths:
                return json.loads(paths[0].read_text())
            time.sleep(.01)
        self.fail("Metadata not finalized")

    def test_exact_payload_and_no_auth_log(self):
        body = b'{"messages": [ {"content": "exact\\nspacing"} ]}'
        self.assertEqual(self.send(body), body)
        self.assertEqual(self.calls, [body])
        self.assertTrue(self.metadata()["complete"])
        self.assertEqual((self.directory / "0001-request.body").read_bytes(), body)
        self.assertEqual((self.directory / "0001-response.body").read_bytes(), body)
        for path in self.directory.iterdir():
            self.assertNotIn(b"secret-canary", path.read_bytes())

    def test_stream_bytes_preserved(self):
        expected = b'data: {"delta":"a"}\n\ndata: [DONE]\n\n'
        self.assertEqual(self.send(b"stream"), expected)
        self.assertTrue(self.metadata()["complete"])
        self.assertEqual((self.directory / "0001-response.body").read_bytes(), expected)

    def test_status_preserved(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.send(b"error")
        self.assertEqual(caught.exception.code, 429)
        self.assertEqual(caught.exception.read(), b"error")
        self.assertEqual(self.metadata()["status"], 429)

    def test_wrong_auth_not_forwarded_or_captured(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.send(b"private", token="wrong")
        self.assertEqual(caught.exception.code, 401)
        self.assertEqual(self.calls, [])
        self.assertEqual(list(self.directory.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
