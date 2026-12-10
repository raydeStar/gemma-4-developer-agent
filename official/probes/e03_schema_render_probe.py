"""Canonical schema spelling render test; no token generation or tool execution."""

import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from gguf_speed_trial import gpu_state, save


ROOT = Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "runs/gguf-bench-e03b-capture-fastapi_14482-20260926t0150"
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z/manifest.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical_schema(schema):
    result = copy.deepcopy(schema)
    if not isinstance(result, dict):
        return result
    if isinstance(result.get("type"), str):
        result["type"] = result["type"].lower()
    for old, new in (("any_of", "anyOf"), ("one_of", "oneOf"), ("all_of", "allOf")):
        if old in result:
            if new in result:
                raise ValueError("Conflicting schema keywords; do not guess")
            result[new] = result.pop(old)
    for key in ("anyOf", "oneOf", "allOf"):
        if key in result:
            result[key] = [canonical_schema(item) for item in result[key]]
    for key in ("items", "additionalProperties", "not"):
        if isinstance(result.get(key), dict):
            result[key] = canonical_schema(result[key])
    if "properties" in result:
        result["properties"] = {key: canonical_schema(value) for key, value in result["properties"].items()}
    return result


def declaration(prompt):
    start = prompt.index("<|tool>declaration:read_file")
    end = prompt.index("<tool|>", start) + len("<tool|>")
    return prompt[start:end]


def main():
    qualified = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    command = qualified["command"].copy()
    command[command.index("--alias") + 1] += ",gemma-4-31b-it-qat-w4a16-ct"
    expected = {
        command[0]: qualified["server_exe_sha256"],
        command[command.index("-m") + 1]: qualified["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: qualified["assistant_gguf_sha256"],
    }
    for name, digest in expected.items():
        if sha(Path(name)) != digest:
            raise RuntimeError(f"Frozen artifact changed: {Path(name).name}")
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise RuntimeError("Preserving other GPU work; render probe did not launch")
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", 8001))
    request_path = CAPTURE / "http-capture/0018-request.body"
    meta = json.loads((request_path.parent / "0018-meta.json").read_text())
    if sha(request_path) != meta["request_sha256"]:
        raise RuntimeError("Captured request changed")
    original = json.loads(request_path.read_bytes())
    candidate = copy.deepcopy(original)
    for tool in candidate["tools"]:
        tool["function"]["parameters"] = canonical_schema(tool["function"]["parameters"])
    if candidate["messages"] != original["messages"]:
        raise RuntimeError("Schema test changed history")
    prefix = sorted((CAPTURE / "rendered-prompts").glob("*.txt"))[-1]
    output = ROOT / "runs" / ("e03c-schema-render-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir()
    for path in (Path(__file__), ROOT / "E03c-schema-render-probe.md"):
        (output / path.name).write_bytes(path.read_bytes())
    save(output / "manifest.json", {"diagnostic_only": True, "inference": False,
        "command": command, "artifact_sha256": expected, "captured_request_sha256": sha(request_path),
        "saved_prefix_sha256": sha(prefix), "plan_sha256": sha(ROOT / "E03c-schema-render-probe.md"),
        "runner_sha256": sha(Path(__file__)), "gpu_before": before})
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LLAMA_API_KEY"] = token
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(route, body=None, timeout=30):
        req = urllib.request.Request("http://127.0.0.1:8001" + route,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with opener.open(req, timeout=timeout) as response:
            return json.load(response)

    receipt = {"status": "incomplete"}
    process = None
    timer = None
    began = time.monotonic()
    print(f"Render-only receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env,
                stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            timer = threading.Timer(240, lambda: process.kill() if process.poll() is None else None)
            timer.daemon = True
            timer.start()
            while True:
                if process.poll() is not None or time.monotonic() - began > 120:
                    raise RuntimeError("Owned server failed startup budget")
                try:
                    if request("/health", timeout=3).get("status") == "ok":
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            prompts = {}
            for label, body in (("original", original), ("canonical", candidate)):
                save(output / f"{label}-request.json", body)
                rendered = request("/apply-template", body)
                save(output / f"{label}-render.json", rendered)
                prompts[label] = rendered["prompt"]
            saved = prefix.read_text(encoding="utf-8")
            original_declaration = declaration(prompts["original"])
            candidate_declaration = declaration(prompts["canonical"])
            receipt.update(status="completed-render-only", original_prefix_matches_saved=(prompts["original"] == saved),
                           original_read_file_declaration=original_declaration,
                           canonical_read_file_declaration=candidate_declaration,
                           declaration_changed=original_declaration != candidate_declaration,
                           canonical_still_has_empty_type='type:<|"|><|"|>' in candidate_declaration,
                           generated_tokens=0)
    except Exception as error:
        receipt.update(status="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if timer:
            timer.cancel()
        with socket.socket() as check:
            receipt["listener_remains"] = check.connect_ex(("127.0.0.1", 8001)) == 0
        receipt.update(elapsed_seconds=time.monotonic() - began, gpu_after=gpu_state())
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt["status"] != "completed-render-only":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
