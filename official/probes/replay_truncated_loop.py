"""Bounded raw-prompt replay of the saved rich_3894 pre-loop continuation.

This does not execute model-generated commands or reproduce the harness tool loop.
"""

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
FIXTURE = ROOT / "diagnostics/truncated-tool-output"
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z/manifest.json"
PORT = 8001
CAPS = (16384, 2048)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def request(opener, base: str, route: str, token: str, body=None, timeout=10):
    req = urllib.request.Request(
        base + route,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with opener.open(req, timeout=timeout) as response:
        return json.load(response)


def loop_observations(content: str) -> dict:
    lines = content.splitlines()
    dots = sum(line.strip() == "..." for line in lines)
    return {
        "response_chars": len(content),
        "lines": len(lines),
        "standalone_ellipsis_lines": dots,
        "ellipsis_line_fraction": round(dots / len(lines), 4) if lines else 0,
        "mentions_missing_success": "success" in content.lower() and "missing" in content.lower(),
        "mentions_submit_patch": "submit_patch" in content,
        "ends_in_ellipsis": bool(lines and lines[-1].strip() == "..."),
    }


def main() -> None:
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise SystemExit(f"GPU belongs to other work; replay did not start: {before}")
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", PORT))

    qualified = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    command = qualified["command"].copy()
    expected = {
        command[0]: qualified["server_exe_sha256"],
        command[command.index("-m") + 1]: qualified["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: qualified["assistant_gguf_sha256"],
    }
    for name, digest in expected.items():
        if sha256(Path(name)) != digest:
            raise RuntimeError(f"Frozen runtime artifact changed: {Path(name).name}")

    prompt_path = FIXTURE / "pre-loop-rendered-prompt.txt"
    original_response_path = FIXTURE / "runaway-response.txt"
    prompt = prompt_path.read_bytes().decode("utf-8")
    original_response = original_response_path.read_text(encoding="utf-8")
    if not prompt.endswith(("<|channel>thought\r\n", "<|channel>thought\n")):
        raise RuntimeError("Saved prompt ending changed; inspect before replay")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / f"truncated-loop-replay-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LLAMA_API_KEY"] = token
    base = f"http://127.0.0.1:{PORT}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    manifest = {
        "diagnostic_only": True,
        "task": "rich_3894 historical calibration; outside development and holdout slices",
        "scope": "Raw /completion on saved rendered prompt. No harness tool grammar, no command execution, no task verifier.",
        "comparison": "Same prompt/model/backend/sampling/seed; n_predict only changes from 16384 to 2048.",
        "limits": "Original seed is unavailable; raw continuation is not an exact harness replay or causal attribution.",
        "qualified_profile": qualified["profile"],
        "qualified_manifest_sha256": sha256(QUALIFIED),
        "prompt_sha256": sha256(prompt_path),
        "original_response_sha256": sha256(original_response_path),
        "artifact_sha256": expected,
        "gpu_before": before,
        "caps": CAPS,
        "sampling": {"temperature": 0.2, "top_p": 0.95, "top_k": 64, "min_p": 0.05, "seed": 42,
                     "cache_prompt": False},
        "command": command,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "stop_rules": "120s startup, 600s each request, 900s hard server watchdog; stop owned server on all exits.",
    }
    save(output / "manifest.json", manifest)
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    receipt = {"outcome": "incomplete", "replays": [], "original_observations":
               loop_observations(original_response)}
    process = None
    watchdog = None
    monitor = None
    stop = threading.Event()
    started = time.monotonic()

    def telemetry():
        with (output / "gpu.jsonl").open("w", encoding="utf-8") as stream:
            while not stop.is_set():
                try:
                    stream.write(json.dumps({"elapsed_seconds": time.monotonic() - started,
                                             **gpu_state()}) + "\n")
                    stream.flush()
                except Exception as error:
                    stream.write(json.dumps({"error": str(error)}) + "\n")
                stop.wait(2)

    print(f"Diagnostic receipts: {output}", flush=True)
    try:
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env, stdout=log,
                                       stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            save(output / "process.json", {"pid": process.pid})
            watchdog = threading.Timer(900, lambda: process.kill() if process.poll() is None else None)
            watchdog.daemon = True
            watchdog.start()
            monitor = threading.Thread(target=telemetry, daemon=True)
            monitor.start()
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Owned server exited before ready: {process.returncode}")
                if time.monotonic() - started > 120:
                    raise TimeoutError("Replay server startup exceeded 120 seconds")
                try:
                    if request(opener, base, "/health", token, timeout=3).get("status") == "ok":
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)

            loaded_log = (output / "server.log").read_text(encoding="utf-8", errors="replace")
            if "offloaded 61/61 layers to GPU" not in loaded_log or "offloaded 5/5 layers to GPU" not in loaded_log:
                raise RuntimeError("Qualified all-GPU main/draft placement not observed")
            receipt["startup_seconds"] = time.monotonic() - started
            for cap in CAPS:
                body = {"prompt": prompt, "n_predict": cap, "temperature": 0.2,
                        "top_p": 0.95, "top_k": 64, "min_p": 0.05, "seed": 42,
                        "cache_prompt": False}
                label = f"cap-{cap}"
                save(output / f"{label}-request.json", body)
                began = time.monotonic()
                response = request(opener, base, "/completion", token, body, timeout=600)
                save(output / f"{label}-response.json", response)
                content = response.get("content", "")
                (output / f"{label}-content.txt").write_text(content, encoding="utf-8")
                row = {"cap": cap, "wall_seconds": time.monotonic() - began,
                       "timings": response.get("timings"), "stopped_eos": response.get("stopped_eos"),
                       "stopped_limit": response.get("stopped_limit"),
                       "observations": loop_observations(content)}
                receipt["replays"].append(row)
                save(output / "receipt.json", receipt)
                print(json.dumps(row), flush=True)
            receipt["outcome"] = "bounded-raw-continuation-pair-completed"
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure",
                       error=f"{type(error).__name__}: {error}")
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
            check.settimeout(2)
            receipt["listener_remains"] = check.connect_ex(("127.0.0.1", PORT)) == 0
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
        print("The diagnostic server has departed quietly.", flush=True)
    if receipt["outcome"] != "bounded-raw-continuation-pair-completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
