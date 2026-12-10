"""CPU-only authenticated HTTP canary, bound solely to the Windows WSL adapter."""

import argparse
import http.server
import json
import secrets
import subprocess
import threading


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    args = parser.parse_args()
    token = secrets.token_hex(24)
    marker = secrets.token_hex(12)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/canary" or self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(403)
                return
            payload = json.dumps({"marker": marker}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with http.server.ThreadingHTTPServer((args.host, 8001), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            command = ["wsl.exe", "-d", "Ubuntu-22.04", "--exec", "curl", "--noproxy", args.host,
                       "--silent", "--show-error", "--fail", "--max-time", "10",
                       "-H", "Authorization: Bearer " + token, f"http://{args.host}:8001/canary"]
            result = subprocess.run(command, capture_output=True, text=True, timeout=15,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            passed = result.returncode == 0 and not result.stderr.strip() and json.loads(result.stdout).get("marker") == marker
            print(json.dumps({"host": args.host, "port": 8001, "wsl_canary_passed": passed,
                              "curl_exit": result.returncode, "error": result.stderr.strip(),
                              "scope": "WSL-only adapter; no firewall or networking settings changed"}))
        finally:
            server.shutdown()
            thread.join(timeout=2)
    if not passed:
        raise SystemExit(1)
    print("Canary passed; the bridge is sound, and the butler has closed the gate.")


if __name__ == "__main__":
    main()
