"""Windows owner of one bounded fast-profile official harness smoke, without speed tuning."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from gguf_speed_trial import gpu_state, save
from bench_ledger import validate_slice
from http_capture_proxy import CaptureProxy


ROOT = Path(__file__).resolve().parents[2]
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z"
AGENT_HASHES = {
    "e0-neutral": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
    "e1-output-cap": "71c52f814f4dd27b878d13b2ff28a244e92719e832357ba84302f1fe0efc0abd",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", choices=tuple(AGENT_HASHES), default="e0-neutral")
    parser.add_argument("--task-id", default="rich_3894")
    parser.add_argument("--experiment-id")
    parser.add_argument("--arm", choices=("neutral", "capped"))
    parser.add_argument("--trial", type=int)
    parser.add_argument("--run-name")
    parser.add_argument("--capture-http", action="store_true", help="Private E03b diagnostic capture; not a campaign trial")
    args = parser.parse_args()
    benchmark_run = args.task_id != "rich_3894"
    if benchmark_run:
        validate_slice()
        dev = json.loads((ROOT / "benchmarks/dev-v2.json").read_text(encoding="utf-8"))
        task_meta = next((item for item in dev["tasks"] if item["task_id"] == args.task_id), None)
        if task_meta is None:
            raise ValueError("Only frozen dev-v2 tasks are allowed in benchmark runs.")
        if (args.experiment_id, args.arm, args.submission) not in (
            ("B00-neutral", "neutral", "e0-neutral"),
            ("E01-output-cap", "capped", "e1-output-cap"),
            ("E03b-capture", "capped", "e1-output-cap"),
        ) or args.trial is None or args.trial < 1:
            raise ValueError("Benchmark experiment, arm, submission, and trial must match the frozen plan.")
        if args.capture_http != (args.experiment_id == "E03b-capture"):
            raise ValueError("HTTP capture must be explicitly labeled E03b-capture, outside the campaign.")
        if not args.run_name or not re.fullmatch(r"gguf-bench-[a-z0-9_-]+", args.run_name):
            raise ValueError("Benchmark run name must be an explicit safe gguf-bench identifier.")
    else:
        raise ValueError("This runner is reserved for the qualified dev-v2 campaign; historical calibration is archived.")
    agent_path = ROOT / "submissions" / args.submission / "agent.yaml"
    agent_hash = hashlib.sha256(agent_path.read_bytes()).hexdigest()
    if agent_hash != AGENT_HASHES[args.submission]:
        raise RuntimeError(f"Frozen agent configuration changed: {args.submission}")
    route = subprocess.run(["wsl.exe", "-d", "Ubuntu-22.04", "--exec", "ip", "-j", "route", "show", "default"],
                           capture_output=True, text=True, check=True, timeout=10)
    routes = json.loads(route.stdout)
    if len(routes) != 1:
        raise RuntimeError("Ambiguous WSL route; no server launched.")
    host = routes[0]["gateway"]
    with socket.socket() as guard:
        guard.bind((host, 8001))  # Fails if this is not an owned local adapter, or port is occupied.
    if args.capture_http:
        with socket.socket() as guard:
            guard.bind((host, 8002))
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise RuntimeError(f"Not enough free GPU memory; preserving other jobs: {before}")
    old_manifest = json.loads((QUALIFIED / "manifest.json").read_text())
    command = old_manifest["command"].copy()
    command[command.index("--host") + 1] = host
    command[command.index("--alias") + 1] += ",gemma-4-31b-it-qat-w4a16-ct"
    print("Verifying the frozen main/draft model identities before GPU launch.", flush=True)
    expected_hashes = {
        command[command.index("-m") + 1]: old_manifest["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: old_manifest["assistant_gguf_sha256"],
        command[0]: old_manifest["server_exe_sha256"],
    }
    for name, expected in expected_hashes.items():
        with Path(name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise RuntimeError(f"Qualified artifact changed: {Path(name).name}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    prefix = "gguf-smoke" if args.submission == "e0-neutral" else "gguf-output-cap"
    output = ROOT / "runs" / (args.run_name or f"{prefix}-{stamp}")
    output.mkdir()
    command.extend(["--log-prompts-dir", str(output / "rendered-prompts")])
    save(output / "manifest.json", {"profile": old_manifest["profile"], "qualified_speed_run": str(QUALIFIED),
        "actual_model_repo": "google/gemma-4-31B-it-qat-q4_0-gguf", "command": command,
        "artifact_sha256": expected_hashes, "gpu_before": before,
        "explicit_alias_mapping": {"gemma-4-31b-it-qat-w4a16-ct": "local-gemma4-31b-qat-q4_0-standin"},
        "network": {"bind": host, "port": 8001, "scope": "private WSL adapter only",
                    "auth": "random per-run bearer token in process environment, not persisted"},
        "budgets": {"startup_seconds": 120, "agent_minutes": 4, "tool_calls": 60, "turns": 40,
                    "command_timeout_seconds": 60, "harness_watchdog_seconds": 450, "server_watchdog_seconds": 900},
        "task": args.task_id, "agent": f"submissions/{args.submission}", "agent_sha256": agent_hash,
        "sandbox_profile": task_meta["sandbox_profile"],
        "verifier_control_receipt": task_meta["verifier_control_receipt"],
        "experiment_id": args.experiment_id, "arm": args.arm, "trial": args.trial,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "diagnostic_only": args.capture_http,
        "capture_plan_sha256": hashlib.sha256((ROOT / "E03b-exact-envelope-capture.md").read_bytes()).hexdigest() if args.capture_http else None,
        "instrumentation_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (Path(__file__), ROOT / "official/probes/http_capture_proxy.py")},
        "speed_tuning": False,
        "boundary": "Single local GGUF stand-in smoke; no official checkpoint equivalence or agent improvement claim."})
    for script in [Path(__file__), ROOT / "official/probes/gguf_smoke_wsl.py", agent_path,
                   agent_path.with_name("eval_config.yaml"), ROOT / "official/probes/http_capture_proxy.py"]:
        (output / script.name).write_bytes(script.read_bytes())
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LLAMA_API_KEY"] = token
    base = f"http://{host}:8001"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    process = None
    helper = None
    watchdog = None
    monitor = None
    capture = None
    stop = threading.Event()
    receipt = {"outcome": "incomplete"}
    started = time.monotonic()

    def telemetry():
        with (output / "gpu.jsonl").open("w", encoding="utf-8") as stream:
            while not stop.is_set():
                try:
                    stream.write(json.dumps({"elapsed_seconds": time.monotonic() - started, **gpu_state()}) + "\n")
                    stream.flush()
                except Exception as error:
                    stream.write(json.dumps({"error": str(error)}) + "\n")
                stop.wait(2)

    print(f"Smoke receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env, stdout=log,
                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            save(output / "windows-process.json", {"pid": process.pid})
            watchdog = threading.Timer(900, lambda: process.kill() if process.poll() is None else None)
            watchdog.daemon = True
            watchdog.start()
            monitor = threading.Thread(target=telemetry, daemon=True)
            monitor.start()
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited at startup: {process.returncode}")
                if time.monotonic() - started > 120:
                    raise TimeoutError("Startup cap reached")
                try:
                    req = urllib.request.Request(base + "/health", headers={"Authorization": "Bearer " + token})
                    with opener.open(req, timeout=3) as response:
                        if json.load(response).get("status") == "ok":
                            break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            log_text = (output / "server.log").read_text(errors="replace")
            if "offloaded 61/61 layers to GPU" not in log_text or "offloaded 5/5 layers to GPU" not in log_text:
                raise RuntimeError("Qualified main/draft GPU placement not observed")
            receipt["startup_seconds"] = time.monotonic() - started
            if args.capture_http:
                capture = CaptureProxy(host, 8002, host, 8001, token, output / "http-capture")
                capture.start()
            linux_script = "/mnt/c/" + (ROOT / "official/probes/gguf_smoke_wsl.py").as_posix()[3:]
            cache_tmpdir = ("/tmp/gemma4-compat-v1-20260925" if task_meta["sandbox_profile"] == "fastapi-curated-v1"
                            else "/tmp/gemma4-standard-v1-20260925")
            helper_command = ["wsl.exe", "-d", "Ubuntu-22.04", "--exec", "env",
                f"TMPDIR={cache_tmpdir}",
                "/home/raydestar/gemma4-recon/.venv-harness/bin/python", linux_script]
            save(output / "wsl-command.json", helper_command)
            settings = {"run_name": output.name, "host": host,
                        "base_url": (f"http://{host}:8002" if capture else base) + "/v1",
                        "api_key": token, "submission": args.submission, "agent_sha256": agent_hash,
                        "task_id": args.task_id, "sandbox_profile": task_meta["sandbox_profile"],
                        "verifier_control_receipt": task_meta["verifier_control_receipt"]}
            with (output / "wsl-supervisor.log").open("w", encoding="utf-8") as helper_log:
                helper = subprocess.Popen(helper_command, stdin=subprocess.PIPE, stdout=helper_log,
                    stderr=subprocess.STDOUT, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
                helper.communicate(json.dumps(settings), timeout=680)
            receipt["wsl_exit_code"] = helper.returncode
            receipt["wsl"] = json.loads((output / "wsl-receipt.json").read_text())
            receipt["outcome"] = receipt["wsl"]["outcome"]
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if capture:
            capture.close()
            receipt["http_capture"] = {"requests": len(capture.records),
                "complete": sum(row["complete"] for row in capture.records),
                "transport_errors": [row for row in capture.records if not row["complete"]]}
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if watchdog:
            watchdog.cancel()
        stop.set()
        if monitor:
            monitor.join(timeout=12)
        receipt["elapsed_seconds"] = time.monotonic() - started
        receipt["server_exit"] = process.poll() if process else None
        receipt["gpu_after"] = gpu_state()
        with socket.socket() as check:
            check.settimeout(2)
            receipt["listener_remains"] = check.connect_ex((host, 8001)) == 0
        receipt["wsl_helper_still_running"] = helper is not None and helper.poll() is None
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
        print("Smoke server stopped. The verdict, not the fan noise, gets the last word.", flush=True)
    if receipt["outcome"] != "one-task-completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
