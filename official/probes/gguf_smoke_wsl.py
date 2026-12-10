"""Linux supervisor for one unchanged official CLI task, with exact resource ownership."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request


IMAGE_TAG = "swebench-sandbox:compat-v1"
IMAGE_ID = "sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d"
ORIGINAL_IMAGE_ID = "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6"
TASKS_SHA = "e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6"
PROFILE_TMPDIR = {"fastapi-curated-v1": "/tmp/gemma4-compat-v1-20260925",
                  "standard-v1": "/tmp/gemma4-standard-v1-20260925"}
AGENT_HASHES = {
    "e0-neutral": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
    "e1-output-cap": "71c52f814f4dd27b878d13b2ff28a244e92719e832357ba84302f1fe0efc0abd",
}
ALIAS = "gemma-4-31b-it-qat-w4a16-ct"


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def main():
    import docker

    settings = json.load(sys.stdin)
    submission = settings["submission"]
    task_id = settings["task_id"]
    if submission not in AGENT_HASHES or settings["agent_sha256"] != AGENT_HASHES[submission]:
        raise RuntimeError("Unknown or unfrozen submission configuration.")
    root = Path(__file__).resolve().parents[2]
    dev = json.loads((root / "benchmarks/dev-v2.json").read_text())
    task_meta = next((item for item in dev["tasks"] if item["task_id"] == task_id), None)
    if task_meta is None:
        raise RuntimeError("Task is not in the qualified frozen dev-v2 slice.")
    profile = task_meta["sandbox_profile"]
    if (settings["sandbox_profile"] != profile or
            settings["verifier_control_receipt"] != task_meta["verifier_control_receipt"] or
            os.environ.get("TMPDIR") != PROFILE_TMPDIR[profile]):
        raise RuntimeError("Sandbox profile, control binding or isolated cache changed.")
    output = root / "runs" / settings["run_name"]
    if output.parent != root / "runs" or not output.is_dir():
        raise RuntimeError("Run directory must already exist directly inside runs.")
    data = root / "official/competition"
    task_file = (root / "official/local-compat-bundle/tasks.jsonl" if profile == "fastapi-curated-v1"
                 else data / "tasks.jsonl")
    for path, expected in [(task_file, TASKS_SHA),
                           (root / "submissions" / submission / "agent.yaml", AGENT_HASHES[submission])]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Frozen input changed: {path.name}")
    controls_path = root / task_meta["verifier_control_receipt"]
    controls = json.loads(controls_path.read_text())
    controls_manifest = json.loads((controls_path.parent / "manifest.json").read_text())
    if (not controls["qualified"] or controls["unchanged"]["resolved"] or
            not controls["reference"]["resolved"] or controls_manifest["task_id"] != task_id or
            controls_manifest["image_id"] != IMAGE_ID or
            controls_manifest["cache_tmpdir"] != PROFILE_TMPDIR[profile]):
        raise RuntimeError("Task-specific unchanged/reference controls are invalid.")
    client = docker.from_env()
    base_image = client.images.get(IMAGE_TAG)
    if base_image.id != IMAGE_ID:
        raise RuntimeError("Sandbox image identity changed; do not reuse old controls.")
    tag = "gemma-recon-smoke:" + settings["run_name"].rsplit("-", 1)[-1].lower()
    try:
        client.images.get(tag)
    except docker.errors.ImageNotFound:
        pass
    else:
        raise RuntimeError("This run's ownership tag already exists.")
    # This is another name for identical image bytes, not a rebuilt environment.
    base_image.tag(*tag.split(":"))
    save(output / "wsl-preflight.json", {"image_id": IMAGE_ID, "ownership_image_tag": tag,
        "tasks_sha256": TASKS_SHA, "agent_sha256": AGENT_HASHES[submission],
        "sandbox_profile": profile, "wheel_source": controls_manifest["wheel_source"],
        "cache_tmpdir": PROFILE_TMPDIR[profile],
        "controls_reused": str(controls_path.relative_to(root)),
        "running_containers_before": [item.id for item in client.containers.list()]})
    base = settings["base_url"]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(route, body=None):
        req = urllib.request.Request(base + route,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + settings["api_key"]})
        with opener.open(req, timeout=90) as response:
            return json.load(response)

    receipt = {"outcome": "incomplete", "agent_invocations": 0}
    child = None
    started = time.monotonic()
    try:
        models = request("/models")
        save(output / "wsl-models.json", models)
        advertised = {row["id"] for row in models["data"]}
        advertised.update(alias for row in models["data"] for alias in row.get("aliases", []))
        if ALIAS not in advertised:
            raise RuntimeError("Required harness routing alias is absent.")
        tool = {"type": "function", "function": {"name": "run_command",
            "description": "Execute a shell command in a repository sandbox.",
            "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                           "required": ["command"], "additionalProperties": False}}}
        messages = [{"role": "user", "content": "Call run_command with command exactly printf harness-ok. After receiving its result, report the stdout and stop."}]
        for turn in (1, 2):
            body = {"model": ALIAS, "messages": messages, "tools": [tool], "tool_choice": "auto",
                    "temperature": 0, "max_tokens": 1024, "chat_template_kwargs": {"enable_thinking": False}}
            save(output / f"wsl-request-{turn}.json", body)
            response = request("/chat/completions", body)
            save(output / f"wsl-response-{turn}.json", response)
            message = response["choices"][0]["message"]
            calls = message.get("tool_calls") or []
            if turn == 1:
                if len(calls) != 1 or calls[0]["function"]["name"] != "run_command" or json.loads(calls[0]["function"]["arguments"]) != {"command": "printf harness-ok"}:
                    raise RuntimeError("WSL tool envelope failed; no command was executed.")
                messages.extend([{"role": "assistant", "content": message.get("content"), "tool_calls": calls},
                    {"role": "tool", "tool_call_id": calls[0]["id"],
                     "content": json.dumps({"stdout": "harness-ok", "stderr": "", "exit_code": 0})}])
            elif calls or "harness-ok" not in (message.get("content") or ""):
                raise RuntimeError("WSL synthetic tool-result consumption failed.")
        receipt["wsl_tool_round_trip"] = True
        smoke = output / "smoke"
        smoke.mkdir()
        command = [str(Path(sys.executable).with_name("swegemma")), "eval",
            "--tasks", str(task_file), "--snapshots-dir", str(data / "snapshots"),
            "--submission-dir", str(root / "submissions" / submission), "--results-dir", str(smoke),
            "--image", tag, "--sandbox", "docker", "--task-id", task_id,
            "--timeout-seconds", "60", "--max-tool-calls", "60", "--max-time-minutes", "4",
            "--max-turns", "40", "--concurrency", "1", "--display", "quiet"]
        save(smoke / "command.json", command)
        env = os.environ.copy()
        env.update(MODEL_PROXY_URL=base, MODEL_PROXY_API_KEY=settings["api_key"],
                   OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                   NO_PROXY=settings["host"], no_proxy=settings["host"])
        print(f"WSL tool round-trip passed. Launching one official CLI task with {submission}.", flush=True)
        with (smoke / "console.log").open("w", encoding="utf-8") as log:
            child = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
            save(output / "linux-process.json", {"pid": child.pid, "process_group": child.pid})
            receipt["agent_invocations"] = 1
            receipt["cli_exit_code"] = child.wait(timeout=450)
        rows = [json.loads(line) for line in (smoke / "task_results.jsonl").read_text().splitlines() if line.strip()]
        if len(rows) != 1 or rows[0]["instance_id"] != task_id:
            raise RuntimeError("Unexpected result task identity or count.")
        row = rows[0]
        receipt["result"] = {key: row.get(key) for key in (
            "instance_id", "resolved", "error", "test_exit_code", "duration_seconds",
            "tool_calls", "total_llm_calls", "agent_patch_size")}
        receipt["outcome"] = "one-task-completed" if child.returncode == 0 else "cli-failure-with-result"
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if child is not None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=5)
        removed = []
        for item in client.containers.list(all=True, filters={"ancestor": IMAGE_ID}):
            item.reload()
            if item.attrs["Config"]["Image"] == tag:
                item.stop(timeout=3)
                item.remove()
                removed.append(item.id)
        client.images.remove(tag, noprune=True)
        receipt["cleanup"] = {"own_leftover_containers_removed": removed,
                              "temporary_image_alias_removed": tag,
                              "original_image_preserved": client.images.get("swebench-sandbox:recon").id == ORIGINAL_IMAGE_ID,
                              "compat_image_preserved": client.images.get(IMAGE_TAG).id == IMAGE_ID}
        client.close()
        receipt["elapsed_seconds"] = time.monotonic() - started
        save(output / "wsl-receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt["outcome"] != "one-task-completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
