"""One bounded local server/endpoint qualification; never evaluates a task."""

from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def request(base, body=None, timeout=5):
    url = base + ("/models" if body is None else "/chat/completions")
    req = urllib.request.Request(
        url, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer EMPTY"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--enforce-eager", action="store_true")
    parser.add_argument("--prefetch-local-patch", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--controls-receipt", type=Path)
    args = parser.parse_args()
    if args.prefetch_local_patch and not args.enforce_eager:
        raise SystemExit("The approved prefetch candidate retains eager mode; pass --enforce-eager.")
    root = Path(__file__).resolve().parents[2]
    runtime = Path("/home/raydestar/gemma4-recon")
    model = root / "official/model/weights-v2"
    alias = "gemma-4-31b-it-qat-w4a16-ct"
    base = "http://127.0.0.1:8000/v1"
    if args.smoke:
        if not args.controls_receipt or not Path("/var/run/docker.sock").is_socket():
            raise SystemExit("Smoke requires qualified verifier controls and working Ubuntu Docker integration.")
        controls = json.loads(args.controls_receipt.read_text())
        if controls["unchanged"]["resolved"] or not controls["reference"]["resolved"]:
            raise SystemExit("Verifier controls are not qualified.")
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", 8000))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = root / "runs" / f"capacity-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    command = [
        str(runtime / ".venv-inference-local-compat/bin/vllm"), "serve", str(model),
        "--served-model-name", alias, "--host", "127.0.0.1", "--port", "8000",
        "--tensor-parallel-size", "1", "--max-model-len", "32768", "--max-num-seqs", "1",
        "--gpu-memory-utilization", "0.90", "--cpu-offload-gb", "8",
        "--enable-auto-tool-choice", "--tool-call-parser", "gemma4", "--reasoning-parser", "gemma4",
        "--chat-template", str(model / "chat_template.jinja"), "--limit-mm-per-prompt", '{"image":0}',
    ]
    if args.enforce_eager:
        command.append("--enforce-eager")
    if args.prefetch_local_patch:
        command[0:1] = [str(runtime / ".venv-inference-local-compat/bin/python"),
                        str(root / "official/probes/prefetch_compat_launcher.py")]
        command[command.index("--cpu-offload-gb") + 1] = "0"
        command.extend(["--offload-backend", "prefetch", "--offload-group-size", "2",
                        "--offload-num-in-group", "1", "--offload-prefetch-step", "1"])
    manifest = {
        "profile": "inference-local-compat-v1",
        "candidate": ("4090-32k-prefetch1of2-eager-bytefix-v3" if args.prefetch_local_patch else
                      "4090-32k-offload8-eager-v2" if args.enforce_eager else "4090-32k-offload8-v1"),
        "started_at": datetime.now(timezone.utc).isoformat(), "command": command,
        "hypothesis": "Official checkpoint loads on one 4090 using the recorded offload configuration and completes a parsed tool-call/result round trip.",
        "local_prefetch_bytefix": args.prefetch_local_patch,
        "startup_limit_seconds": 600, "request_limit_seconds_each": 180,
        "endpoint_model_requests": 2, "model_weights_changed": False,
        "smoke": {"enabled": args.smoke, "task_id": "rich_3894", "agent_minutes": 4,
                  "max_turns": 40, "max_tool_calls": 60, "outer_timeout_seconds": 450,
                  "controls_receipt": str(args.controls_receipt) if args.controls_receipt else None},
        "success_criterion": "Endpoint exposes exact alias; parsed run_command arguments match; synthetic tool result is consumed.",
        "stop_rule": "Stop on startup/request/contract failure; terminate only this trial's process group; no automatic parameter search.",
        "hashes": {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [
            model / "config.json", model / "chat_template.jinja",
            root / "official/setup/inference-local-compat.requirements.txt",
            root / "submissions/e0-neutral/agent.yaml", Path(__file__).resolve(),
        ]},
        "scope": "Endpoint qualification, optionally one frozen coding smoke task. No benchmark campaign, training, or submission.",
    }
    if args.prefetch_local_patch:
        wrapper = root / "official/probes/prefetch_compat_launcher.py"
        manifest["hashes"][str(wrapper.relative_to(root))] = hashlib.sha256(wrapper.read_bytes()).hexdigest()
        (output / "prefetch_compat_launcher.py").write_bytes(wrapper.read_bytes())
    save(output / "manifest.json", manifest)
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    environment = os.environ.copy()
    environment.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", VLLM_NO_USAGE_STATS="1", OTEL_SDK_DISABLED="true")
    started = time.monotonic()
    receipt = {"outcome": "incomplete", "request_count": 0}
    process = None
    print(f"Trial receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                       env=environment, start_new_session=True)
            save(output / "process.json", {"pid": process.pid, "process_group": process.pid})
            with (output / "gpu-samples.jsonl").open("w", encoding="utf-8") as telemetry:
                while True:
                    sample = subprocess.run([
                        "/usr/lib/wsl/lib/nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                        "--format=csv,noheader,nounits",
                    ], capture_output=True, text=True, timeout=10)
                    telemetry.write(json.dumps({"elapsed_seconds": time.monotonic() - started,
                                                "memory_mib_utilization_percent": sample.stdout.strip()}) + "\n")
                    telemetry.flush()
                    if process.poll() is not None:
                        raise RuntimeError(f"Server exited before readiness with code {process.returncode}")
                    if time.monotonic() - started > 600:
                        raise TimeoutError("Server did not become ready within 600 seconds")
                    if (output / "STOP").exists():
                        raise RuntimeError("Trial stopped by operator")
                    try:
                        models = request(base)
                        break
                    except (urllib.error.URLError, TimeoutError):
                        time.sleep(3)
            save(output / "models.json", models)
            if alias not in [item["id"] for item in models.get("data", [])]:
                raise RuntimeError("Endpoint did not expose the exact permitted model alias")
            receipt["startup_seconds"] = time.monotonic() - started
            print(f"Model ready after {receipt['startup_seconds']:.1f}s; checking two tool envelopes.", flush=True)
            messages = [{"role": "user", "content": "Call run_command with command exactly printf harness-ok. After receiving its result, report the stdout and stop."}]
            tool = {"type": "function", "function": {
                "name": "run_command", "description": "Execute a shell command in a repository sandbox.",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                               "required": ["command"], "additionalProperties": False},
            }}
            for turn in (1, 2):
                body = {"model": alias, "messages": messages, "tools": [tool], "tool_choice": "auto",
                        "temperature": 0.0, "max_tokens": 1024, "chat_template_kwargs": {"enable_thinking": False}}
                save(output / f"request-{turn}.json", body)
                requested = time.monotonic()
                receipt["request_count"] += 1
                result = request(base, body, timeout=180)
                save(output / f"response-{turn}.json", result)
                receipt[f"turn_{turn}"] = {"elapsed_seconds": time.monotonic() - requested, "usage": result.get("usage")}
                message = result["choices"][0]["message"]
                calls = message.get("tool_calls") or []
                if turn == 1:
                    if len(calls) != 1 or calls[0]["function"]["name"] != "run_command":
                        raise RuntimeError("Expected exactly one parsed run_command call")
                    if json.loads(calls[0]["function"]["arguments"]) != {"command": "printf harness-ok"}:
                        raise RuntimeError("Unexpected tool arguments; no command was executed")
                    messages.extend([
                        {"role": "assistant", "content": message.get("content"), "tool_calls": calls},
                        {"role": "tool", "tool_call_id": calls[0]["id"], "content": json.dumps({
                            "status": "ok", "stdout": "harness-ok", "stderr": "", "exit_code": 0})},
                    ])
                elif calls or "harness-ok" not in (message.get("content") or ""):
                    raise RuntimeError("Synthetic tool-result consumption failed")
            receipt["outcome"] = "endpoint-qualified"
            if args.smoke:
                smoke_output = output / "smoke"
                smoke_output.mkdir()
                smoke_command = [
                    str(runtime / ".venv-harness/bin/swegemma"), "eval",
                    "--tasks", str(root / "official/competition/tasks.jsonl"),
                    "--snapshots-dir", str(root / "official/competition/snapshots"),
                    "--submission-dir", str(root / "submissions/e0-neutral"),
                    "--results-dir", str(smoke_output), "--image", "swebench-sandbox:recon",
                    "--sandbox", "docker", "--task-id", "rich_3894", "--timeout-seconds", "60",
                    "--max-tool-calls", "60", "--max-time-minutes", "4", "--max-turns", "40",
                    "--concurrency", "1", "--display", "quiet",
                ]
                save(smoke_output / "command.json", smoke_command)
                smoke_environment = environment.copy()
                smoke_environment.update(MODEL_PROXY_URL=base, MODEL_PROXY_API_KEY="EMPTY",
                                         LITELLM_LOCAL_MODEL_COST_MAP="true")
                print("Endpoint passed; starting exactly one frozen smoke task with explicit caps.", flush=True)
                with (smoke_output / "console.log").open("w", encoding="utf-8") as smoke_log:
                    smoke = subprocess.run(smoke_command, env=smoke_environment, stdout=smoke_log,
                                           stderr=subprocess.STDOUT, timeout=450)
                receipt["smoke_cli_exit_code"] = smoke.returncode
                results = smoke_output / "task_results.jsonl"
                if results.exists():
                    rows = [json.loads(line) for line in results.read_text().splitlines() if line.strip()]
                    receipt["smoke_results"] = [{key: row.get(key) for key in (
                        "instance_id", "resolved", "error", "test_exit_code", "duration_seconds",
                    )} for row in rows]
                    if len(rows) != 1 or rows[0]["instance_id"] != "rich_3894":
                        raise RuntimeError("Unexpected smoke task identity/count")
                else:
                    raise RuntimeError("Smoke CLI produced no per-task result artifact")
                smoke.check_returncode()
                receipt["outcome"] = "endpoint-qualified-smoke-completed"
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if process is not None:
            receipt["server_exit_before_cleanup"] = process.poll()
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
            # The parent may exit before an engine worker; clean only our original group.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            receipt["server_exit_after_cleanup"] = process.returncode
        receipt["elapsed_seconds"] = time.monotonic() - started
        receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
        print("Trial stopped; no unattended model service remains by design.", flush=True)
    if receipt["outcome"] not in {"endpoint-qualified", "endpoint-qualified-smoke-completed"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
