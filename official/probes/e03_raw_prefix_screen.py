"""E03a: paired, command-free raw-prefix diagnostics for local MTP."""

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


ROOT = Path(__file__).resolve().parents[2]
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z/manifest.json"
CANARY = ROOT / "runs/gguf-bench-v2-capped-fastapi_14482-r1-20260925t20082006/wsl-request-1.json"
PREFIXES = {
    "fastapi_14482": ROOT / "runs/gguf-bench-v2-capped-fastapi_14482-r1-20260925t20082006/rendered-prompts/000000083753.txt",
    "rich_4006": ROOT / "runs/gguf-bench-v2-capped-rich_4006-r1-20260925t20082010/rendered-prompts/000000191928.txt",
    "rich_3772": ROOT / "runs/gguf-bench-v2-capped-rich_3772-r1-20260925t20082014/rendered-prompts/000000093908.txt",
}
SCHEDULE = ((17, True), (17, False), (29, False), (29, True))
PORT = 8001


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def request(opener, route: str, token: str, body=None, timeout=10):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}" + route,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with opener.open(req, timeout=timeout) as response:
        return json.load(response)


def shape(content: str) -> dict:
    calls = re.findall(r"<\|tool_call>call:([a-zA-Z_][a-zA-Z_0-9]*)\{", content)
    return {
        "tool_names": calls,
        "tool_call_count": content.count("<|tool_call>call:"),
        "value_delimiters": content.count('<|"|>'),
        "has_tool_response_marker": "<|tool_response>" in content,
        "has_channel_text_in_value": bool(re.search(r"<\|\"\|>[^\n]*<\|channel>", content)),
        "ends_with_tool_call": bool(re.search(r"<tool_call\|>\s*$", content)),
        "characters": len(content),
    }


def main() -> None:
    plan = ROOT / "E03-raw-prefix-screen.md"
    qualified = json.loads(QUALIFIED.read_text(encoding="utf-8"))
    command = qualified["command"].copy()
    expected = {
        command[0]: qualified["server_exe_sha256"],
        command[command.index("-m") + 1]: qualified["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: qualified["assistant_gguf_sha256"],
    }
    for name, sha in expected.items():
        if digest(Path(name)) != sha:
            raise RuntimeError(f"Frozen runtime artifact changed: {Path(name).name}")
    for name, path in PREFIXES.items():
        if not path.is_file() or not path.read_text(encoding="utf-8").endswith(
            ("<|channel>thought\r\n", "<|channel>thought\n", "<|turn>model\r\n", "<|turn>model\n")
        ):
            raise RuntimeError(f"Saved prefix missing or ending changed: {name}")
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise RuntimeError(f"GPU belongs to other work; screen did not start: {before}")
    with socket.socket() as guard:
        guard.bind(("127.0.0.1", PORT))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / f"e03a-raw-prefix-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    manifest = {
        "experiment": "E03a-raw-prefix-screen",
        "plan_sha256": digest(plan),
        "runner_sha256": digest(Path(__file__)),
        "qualified_manifest_sha256": digest(QUALIFIED),
        "canary_sha256": digest(CANARY),
        "prefix_sha256": {name: digest(path) for name, path in PREFIXES.items()},
        "artifact_sha256": expected,
        "schedule": SCHEDULE,
        "gpu_before": before,
        "scope": "Raw continuation only for failures; synthetic chat tool call only for canary. Never execute generated commands.",
        "limitation": "No saved historical HTTP request/response envelopes; cannot attribute ADK parser errors from raw replay.",
    }
    save(output / "manifest.json", manifest)
    receipt = {"status": "incomplete", "rows": []}
    save(output / "receipt.json", receipt)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    print(f"Diagnostic receipts: {output}", flush=True)
    try:
        for block, (seed, mtp) in enumerate(SCHEDULE, 1):
            arm_command = command.copy()
            if not mtp:
                arm_command = arm_command[:arm_command.index("--model-draft")]
            token = secrets.token_hex(32)
            env = os.environ.copy()
            env["LLAMA_API_KEY"] = token
            process = None
            watchdog = None
            started = time.monotonic()
            try:
                with (output / f"server-{block}.log").open("w", encoding="utf-8") as log:
                    process = subprocess.Popen(
                        arm_command, cwd=Path(arm_command[0]).parent, env=env,
                        stdout=log, stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                    watchdog = threading.Timer(900, lambda: process.kill() if process.poll() is None else None)
                    watchdog.daemon = True
                    watchdog.start()
                    while True:
                        if process.poll() is not None:
                            raise RuntimeError(f"Owned server exited before ready: {process.returncode}")
                        if time.monotonic() - started > 120:
                            raise TimeoutError("Startup exceeded 120 seconds")
                        try:
                            if request(opener, "/health", token, timeout=3).get("status") == "ok":
                                break
                        except (urllib.error.URLError, TimeoutError):
                            pass
                        time.sleep(2)
                    loaded = (output / f"server-{block}.log").read_text(encoding="utf-8", errors="replace")
                    if "offloaded 61/61 layers to GPU" not in loaded or (
                        mtp and "offloaded 5/5 layers to GPU" not in loaded
                    ):
                        raise RuntimeError("All-GPU model placement not observed")

                    canary = json.loads(CANARY.read_text(encoding="utf-8"))
                    canary["model"] = "local-gemma4-31b-qat-q4_0-standin"
                    canary["seed"] = seed
                    response = request(opener, "/v1/chat/completions", token, canary, timeout=180)
                    save(output / f"canary-{block}.json", response)
                    calls = response["choices"][0]["message"].get("tool_calls") or []
                    if len(calls) != 1 or calls[0]["function"]["name"] != "run_command" or (
                        json.loads(calls[0]["function"]["arguments"]) != {"command": "printf harness-ok"}
                    ):
                        raise RuntimeError(f"Synthetic tool envelope failed in block {block}; stop before prefixes")

                    for name, path in PREFIXES.items():
                        body = {
                            "prompt": path.read_text(encoding="utf-8"), "n_predict": 2048,
                            "temperature": 0.2, "top_p": 0.95, "top_k": 64,
                            "min_p": 0.05, "seed": seed, "cache_prompt": False,
                        }
                        began = time.monotonic()
                        raw = request(opener, "/completion", token, body, timeout=180)
                        save(output / f"raw-{block}-{name}.json", raw)
                        row = {
                            "block": block, "seed": seed, "mtp": mtp, "prefix": name,
                            "wall_seconds": round(time.monotonic() - began, 3),
                            "timings": raw.get("timings"),
                            "stopped_limit": raw.get("stopped_limit"),
                            "shape": shape(raw.get("content", "")),
                            "gpu_after_call": gpu_state(),
                        }
                        receipt["rows"].append(row)
                        save(output / "receipt.json", receipt)
                        print(json.dumps(row), flush=True)
            finally:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)
                if watchdog is not None:
                    watchdog.cancel()
        receipt["status"] = "completed-raw-diagnostic"
    except Exception as error:
        receipt["status"] = "infrastructure-or-contract-failure"
        receipt["error"] = f"{type(error).__name__}: {error}"
    finally:
        receipt["gpu_after"] = gpu_state()
        with socket.socket() as check:
            check.settimeout(2)
            receipt["listener_remains"] = check.connect_ex(("127.0.0.1", PORT)) == 0
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt["status"] != "completed-raw-diagnostic":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
