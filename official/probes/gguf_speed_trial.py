"""Bounded Windows CUDA stand-in qualification; never runs model-generated commands."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
import statistics
import subprocess
import threading
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "official/gguf-standin"
ALIAS = "local-gemma4-31b-qat-q4_0-standin"
BASE = "http://127.0.0.1:8001"


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def request(route, body=None, timeout=180):
    req = urllib.request.Request(BASE + route,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def gpu_state():
    result = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.used,utilization.gpu",
                             "--format=csv,noheader,nounits"], capture_output=True, text=True,
                            timeout=10, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    total, used, utilization = map(int, result.stdout.strip().split(","))
    return {"total_mib": total, "used_mib": used, "utilization_percent": utilization}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--backend-sampling", action="store_true")
    parser.add_argument("--compare-run", type=Path)
    parser.add_argument("--mtp", action="store_true")
    parser.add_argument("--natural-checks", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.threads <= 16:
        raise SystemExit("Keep the host thread budget between 1 and 16.")
    provenance = json.loads((ASSETS / "provenance.json").read_text())
    model = ASSETS / "gemma-4-31B_q4_0-it.gguf"
    servers = list((ASSETS / "llama-b11146-cuda12").rglob("llama-server.exe"))
    if len(servers) != 1 or model.stat().st_size != provenance["assets"][0]["bytes"]:
        raise SystemExit("Pinned setup incomplete or ambiguous.")
    executable = servers[0]
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", 8001))
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise SystemExit(f"Insufficient free VRAM; no other process will be stopped: {before}")
    output = ROOT / "runs" / ("gguf-speed-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    output.mkdir(parents=True)
    command = [str(executable), "-m", str(model), "--alias", ALIAS,
               "--host", "127.0.0.1", "--port", "8001", "-ngl", "all", "--fit", "off",
               "-c", "32768", "-np", "1", "-fa", "on", "-ctk", "f16", "-ctv", "f16",
               "-b", "1024", "-ub", "256", "-t", str(args.threads), "-tb", str(args.threads),
               "--jinja", "--no-webui", "--no-context-shift", "--perf", "-lv", "4"]
    if args.backend_sampling:
        command.append("--backend-sampling")
    if args.mtp:
        if not args.natural_checks or args.backend_sampling:
            raise SystemExit("MTP requires natural checks and retains baseline host sampling.")
        draft = ASSETS / "qat-assistant-q4_0.gguf"
        if not draft.is_file():
            raise SystemExit("Matching QAT Q4_0 assistant is not prepared.")
        command.extend(["--model-draft", str(draft), "--spec-type", "draft-mtp",
                        "--spec-draft-n-max", "3", "--spec-draft-ngl", "all"])
    manifest = {"profile": "google-qat-q4_0-llamacpp-b11146-cuda12-32k-f16kv",
        "command": command, "provenance": provenance, "gpu_before": before,
        "server_exe_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "scope": "Local GGUF/backend feasibility, not competition capability equivalence or a task score.",
        "target": {"decode_tokens_per_second": 50, "active_sequences": 1,
                   "configured_context": 32768, "prompt_lengths_tested": [128, 4096],
                   "repeats_each": 3, "generated_tokens_each": 256},
        "stop_rules": "600s startup; 180s each request; 1200s hard server watchdog; abort on contract failure.",
        "quality_boundary": "Forced-length throughput is not a quality test. Tiny parsed tool round-trip is only transport evidence.",
        "prompt_recipe": "Synthetic Python repository lines, chat-templated then truncated to 128/4096 token IDs; ignore_eos true, cache_prompt false, temp 0, seed 42.",
        "ambient_load": "Desktop and unrelated Docker jobs retained; this is not an exclusive-host benchmark."}
    manifest["backend_sampling"] = args.backend_sampling
    manifest["profile"] += "-backend-sampling" if args.backend_sampling else "-host-sampling"
    manifest["compare_run"] = str(args.compare_run) if args.compare_run else None
    manifest["natural_checks"] = args.natural_checks
    if args.mtp:
        manifest["profile"] += "-qat-mtp3"
        manifest["assistant_provenance"] = json.loads((ASSETS / "assistant-provenance.json").read_text())
        with draft.open("rb") as stream:
            manifest["assistant_gguf_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    save(output / "manifest.json", manifest)
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    receipt = {"outcome": "incomplete", "benchmark": [], "tool_round_trip": False}
    started = time.monotonic()
    process = None
    stop = threading.Event()
    monitor = None
    watchdog = None

    def telemetry():
        with (output / "gpu.jsonl").open("w", encoding="utf-8") as stream:
            while not stop.is_set():
                try:
                    sample = {"elapsed_seconds": time.monotonic() - started, **gpu_state()}
                    stream.write(json.dumps(sample) + "\n")
                    stream.flush()
                except Exception as error:
                    stream.write(json.dumps({"telemetry_error": str(error)}) + "\n")
                stop.wait(2)

    def measured(label, route, body):
        save(output / (label + "-request.json"), body)
        began = time.monotonic()
        response = request(route, body)
        duration = time.monotonic() - began
        save(output / (label + "-response.json"), response)
        return response, {"label": label, "wall_seconds": duration,
                          "usage": response.get("usage"), "timings": response.get("timings")}

    print(f"Trial receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                cwd=executable.parent, creationflags=subprocess.CREATE_NO_WINDOW)
            save(output / "process.json", {"pid": process.pid})
            watchdog = threading.Timer(1200, lambda: process.kill() if process.poll() is None else None)
            watchdog.daemon = True
            watchdog.start()
            monitor = threading.Thread(target=telemetry, daemon=True)
            monitor.start()
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited before ready: {process.returncode}")
                if time.monotonic() - started > 600:
                    raise TimeoutError("Startup exceeded 600 seconds")
                try:
                    health = request("/health", timeout=3)
                    if health.get("status") == "ok":
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            receipt["startup_seconds"] = time.monotonic() - started
            save(output / "models.json", request("/v1/models"))
            save(output / "props.json", request("/props"))
            loaded_log = (output / "server.log").read_text(encoding="utf-8", errors="replace")
            if "offloaded 61/61 layers to GPU" not in loaded_log:
                raise RuntimeError("Expected all 61 layers on GPU; inspect log instead of timing CPU fallback")
            print(f"Ready in {receipt['startup_seconds']:.1f}s; all layers on GPU. Checking tool envelopes.", flush=True)
            messages = [{"role": "user", "content": "Call run_command with command exactly printf harness-ok. After receiving its result, report the stdout and stop."}]
            tool = {"type": "function", "function": {"name": "run_command",
                "description": "Execute a shell command in a repository sandbox.",
                "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                               "required": ["command"], "additionalProperties": False}}}
            for turn in (1, 2):
                body = {"model": ALIAS, "messages": messages, "tools": [tool], "tool_choice": "auto",
                        "temperature": 0, "max_tokens": 1024, "seed": 42,
                        "chat_template_kwargs": {"enable_thinking": False}}
                response, summary = measured(f"tool-{turn}", "/v1/chat/completions", body)
                receipt[f"tool_{turn}"] = summary
                message = response["choices"][0]["message"]
                calls = message.get("tool_calls") or []
                if turn == 1:
                    if len(calls) != 1 or calls[0]["function"]["name"] != "run_command":
                        raise RuntimeError("Expected exactly one parsed run_command call")
                    if json.loads(calls[0]["function"]["arguments"]) != {"command": "printf harness-ok"}:
                        raise RuntimeError("Incorrect tool arguments; no command was executed")
                    messages.extend([{"role": "assistant", "content": message.get("content"), "tool_calls": calls},
                        {"role": "tool", "tool_call_id": calls[0]["id"],
                         "content": json.dumps({"stdout": "harness-ok", "stderr": "", "exit_code": 0})}])
                elif calls or "harness-ok" not in (message.get("content") or ""):
                    raise RuntimeError("Synthetic tool result was not consumed correctly")
            receipt["tool_round_trip"] = True
            text = "Explain the following synthetic repository functions and suggest edge-case unit tests.\n"
            text += "\n".join(f"def clamp_{i}(value, lower=0, upper=100): return max(lower, min(value, upper))" for i in range(400))
            formatted = request("/apply-template", {"messages": [{"role": "user", "content": text}],
                                 "chat_template_kwargs": {"enable_thinking": False}})["prompt"]
            tokens = request("/tokenize", {"content": formatted, "add_special": True})["tokens"]
            if len(tokens) < 4096:
                raise RuntimeError("Synthetic prompt shorter than frozen length")
            for length in (128, 4096):
                body = {"prompt": tokens[:length], "n_predict": 32, "temperature": 0, "seed": 42,
                        "ignore_eos": True, "cache_prompt": False, "return_tokens": True}
                measured(f"warmup-{length}", "/completion", body)
                body["n_predict"] = 256
                for repeat in range(1, 4):
                    response, summary = measured(f"bench-{length}-{repeat}", "/completion", body)
                    timing = response["timings"]
                    if timing["predicted_n"] != 256 or timing["prompt_n"] != length:
                        raise RuntimeError(f"Benchmark token counts differ: {timing}")
                    summary["prompt_length"] = length
                    receipt["benchmark"].append(summary)
                    print(f"{length}-token prompt, repeat {repeat}: {timing['predicted_per_second']:.2f} decode tok/s", flush=True)
            receipt["decode_medians"] = {str(length): statistics.median(
                row["timings"]["predicted_per_second"] for row in receipt["benchmark"]
                if row["prompt_length"] == length) for length in (128, 4096)}
            receipt["target_met_both_lengths"] = all(rate >= 50 for rate in receipt["decode_medians"].values())
            if args.natural_checks:
                receipt["natural_checks"] = []
                prompts = [
                    "Write a Python function parse_content_range that parses an HTTP Content-Range such as 'bytes 10-19/200'. Reject invalid units, negative numbers, reversed endpoints and impossible totals. Return a tuple. Explain edge cases and include focused unit tests.",
                    "An asyncio.Queue worker calls task_done once after processing and again in a finally block. Explain why ValueError appears, then write a full corrected worker with cancellation handling, an explicit shutdown sentinel, and tests. Distinguish queue bookkeeping from business-level retries.",
                    "Implement stable topological sorting in Python for a directed graph represented by a mapping from nodes to outgoing neighbours. Preserve original insertion order where possible, handle isolated vertices and duplicate edges, and report cycles clearly. Explain complexity and provide tests.",
                ]
                for number, prompt in enumerate(prompts, 1):
                    formatted = request("/apply-template", {"messages": [{"role": "user", "content": prompt}],
                                         "chat_template_kwargs": {"enable_thinking": True}})["prompt"]
                    ids = request("/tokenize", {"content": formatted, "add_special": True})["tokens"]
                    body = {"prompt": ids, "n_predict": 256, "temperature": 0, "seed": 42,
                            "ignore_eos": False, "cache_prompt": False, "return_tokens": True}
                    response, summary = measured(f"natural-{number}", "/completion", body)
                    receipt["natural_checks"].append(summary)
                    print(f"Natural coding prompt {number}: {response['timings']['predicted_per_second']:.2f} decode tok/s", flush=True)
            if args.compare_run:
                comparisons = []
                for row in receipt["benchmark"] + receipt.get("natural_checks", []):
                    label = row["label"]
                    old_request = json.loads((args.compare_run / (label + "-request.json")).read_text())
                    new_request = json.loads((output / (label + "-request.json")).read_text())
                    old_response = json.loads((args.compare_run / (label + "-response.json")).read_text())
                    new_response = json.loads((output / (label + "-response.json")).read_text())
                    comparisons.append({"label": label, "identical_request": old_request == new_request,
                        "nonempty_identical_output_tokens": bool(old_response.get("tokens")) and
                            old_response["tokens"] == new_response.get("tokens")})
                receipt["paired_output_checks"] = comparisons
                receipt["exact_output_token_parity"] = all(
                    row["identical_request"] and row["nonempty_identical_output_tokens"]
                    for row in comparisons)
            receipt["outcome"] = "qualified-local-standin-speed-measured"
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        if watchdog:
            watchdog.cancel()
        stop.set()
        if monitor:
            monitor.join(timeout=12)
        receipt["elapsed_seconds"] = time.monotonic() - started
        receipt["server_exit"] = None if process is None else process.poll()
        receipt["gpu_after"] = gpu_state()
        with socket.socket() as check:
            receipt["listener_remains"] = check.connect_ex(("127.0.0.1", 8001)) == 0
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
        print("Trial stopped; no unattended model service. The GPU may put its feet up.", flush=True)
    if receipt["outcome"] != "qualified-local-standin-speed-measured":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
