"""E03d: exact chat-request paired nullable-scalar projection, no tools executed."""

import copy
from datetime import datetime, timezone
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

from e03_schema_render_probe import ROOT, CAPTURE, QUALIFIED, sha, declaration
from e03_audit_capture import inspect_response
from gguf_speed_trial import gpu_state, save


def project_request(original):
    candidate = copy.deepcopy(original)
    read_tools = [tool for tool in candidate["tools"] if tool["function"]["name"] == "read_file"]
    if len(read_tools) != 1:
        raise ValueError("Expected exactly one read_file declaration")
    props = read_tools[0]["function"]["parameters"]["properties"]
    expected = {"any_of": [{"type": "INTEGER"}, {"type": "NULL"}], "nullable": True}
    for name in ("start_line", "end_line"):
        if props[name] != expected:
            raise ValueError(f"Unqualified union shape: {name}; do not discard constraints")
        props[name] = {"type": "integer", "nullable": True}
    return candidate


def valid_calls(response, body):
    calls = inspect_response(response, body)
    valid = bool(calls) and all(call.get("json_valid") and call.get("object_arguments")
        and call["declared_tool"] and not call.get("missing_required")
        and not call.get("filepath_marker_leakage") for call in calls)
    wrong_line_types = []
    for choice in response.get("choices", []):
        for call in choice.get("message", {}).get("tool_calls") or []:
            if call["function"]["name"] == "read_file":
                try:
                    args = json.loads(call["function"]["arguments"])
                except (json.JSONDecodeError, TypeError):
                    continue
                if isinstance(args, dict):
                    wrong_line_types.extend(key for key in ("start_line", "end_line")
                        if key in args and args[key] is not None and type(args[key]) is not int)
    return {"valid": valid and not wrong_line_types, "calls": calls, "wrong_line_types": wrong_line_types}


def main():
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise RuntimeError("Preserving other GPU work")
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", 8001))
    request_path = CAPTURE / "http-capture/0018-request.body"
    meta = json.loads((request_path.parent / "0018-meta.json").read_text())
    if sha(request_path) != meta["request_sha256"]:
        raise RuntimeError("Captured input changed")
    original = json.loads(request_path.read_bytes())
    projected = project_request(original)
    qualified = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    command = qualified["command"].copy()
    command[command.index("--alias") + 1] += ",gemma-4-31b-it-qat-w4a16-ct"
    hashes = {command[0]: qualified["server_exe_sha256"],
        command[command.index("-m") + 1]: qualified["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: qualified["assistant_gguf_sha256"]}
    for path, digest in hashes.items():
        if sha(Path(path)) != digest:
            raise RuntimeError("Pinned runtime artifact changed")
    output = ROOT / "runs" / ("e03d-nullable-scalar-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir()
    paths = (Path(__file__), ROOT / "E03d-nullable-scalar-screen.md",
             ROOT / "official/probes/e03_schema_render_probe.py", ROOT / "official/probes/e03_audit_capture.py")
    for path in paths:
        (output / path.name).write_bytes(path.read_bytes())
    schedule = ((17, "original"), (17, "projected"), (29, "projected"), (29, "original"))
    save(output / "manifest.json", {"diagnostic_only": True, "command": command,
        "artifact_sha256": hashes, "input_request_sha256": sha(request_path),
        "source_sha256": {path.name: sha(path) for path in paths}, "schedule": schedule,
        "gpu_before": before, "generated_tool_execution": False})
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LLAMA_API_KEY"] = token
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(route, body=None, timeout=120):
        req = urllib.request.Request("http://127.0.0.1:8001" + route,
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with opener.open(req, timeout=timeout) as response:
            return json.load(response)

    receipt = {"status": "incomplete", "rows": [], "canaries": []}
    process = None
    timer = None
    began = time.monotonic()
    print(f"Nullable-scalar receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env,
                stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            timer = threading.Timer(900, lambda: process.kill() if process.poll() is None else None)
            timer.daemon = True
            timer.start()
            while True:
                if process.poll() is not None or time.monotonic() - began > 120:
                    raise RuntimeError("Startup budget failed")
                try:
                    if request("/health", timeout=3).get("status") == "ok":
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            rendered = {name: request("/apply-template", body) for name, body in
                        (("original", original), ("projected", projected))}
            save(output / "render-gate.json", rendered)
            candidate_decl = declaration(rendered["projected"]["prompt"])
            if any(text not in candidate_decl for text in
                   ('end_line:{nullable:true,type:<|"|>INTEGER<|"|>}',
                    'start_line:{nullable:true,type:<|"|>INTEGER<|"|>}')):
                raise RuntimeError("Projected template did not expose integer types")
            read_tool = next(tool for tool in projected["tools"] if tool["function"]["name"] == "read_file")
            for label, expected in (("integer", {"filepath": "test.py", "start_line": 164, "end_line": 180}),
                                    ("null", {"filepath": "test.py", "start_line": None, "end_line": None})):
                body = {"model": original["model"], "tools": [read_tool], "tool_choice": "auto",
                    "temperature": 0, "max_completion_tokens": 512, "seed": 17,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "messages": [{"role": "user", "content": "Call read_file once with exactly these arguments, including both line fields: " + json.dumps(expected)}]}
                save(output / f"canary-{label}-request.json", body)
                response = request("/v1/chat/completions", body)
                save(output / f"canary-{label}-response.json", response)
                calls = response["choices"][0]["message"].get("tool_calls") or []
                if len(calls) != 1 or calls[0]["function"]["name"] != "read_file" or (
                    json.loads(calls[0]["function"]["arguments"]) != expected):
                    raise RuntimeError(f"Projected {label} canary failed; stop before replay")
                receipt["canaries"].append({"kind": label, "passed": True})
            for index, (seed, arm) in enumerate(schedule, 1):
                body = copy.deepcopy(original if arm == "original" else projected)
                body["seed"] = seed
                label = f"{index}-{arm}-seed{seed}"
                save(output / f"{label}-request.json", body)
                start = time.monotonic()
                response = request("/v1/chat/completions", body)
                save(output / f"{label}-response.json", response)
                usage = response.get("usage", {})
                row = {"seed": seed, "arm": arm, "wall_seconds": time.monotonic() - start,
                    "usage": usage, "finish_reasons": [choice.get("finish_reason") for choice in response["choices"]],
                    **valid_calls(response, body), "gpu_after_call": gpu_state()}
                receipt["rows"].append(row)
                save(output / "receipt.json", receipt)
                print(json.dumps(row), flush=True)
            receipt["status"] = "completed-chat-envelope-screen"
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
    if receipt["status"] != "completed-chat-envelope-screen":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
