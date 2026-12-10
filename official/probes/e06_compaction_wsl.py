"""E06 Linux owner; run the no-write-file candidate with qualified context."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.request

from e03j_owned_process import wait_owned_child, terminate_owned_group


IMAGE_TAG = "swebench-sandbox:compat-v1"
IMAGE_ID = "sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d"
ORIGINAL_IMAGE_ID = "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6"
TASKS_SHA = "e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6"
PROFILE_TMPDIR = {"fastapi-curated-v1": "/tmp/gemma4-compat-v1-20260925",
                  "standard-v1": "/tmp/gemma4-standard-v1-20260925"}
AGENT_HASHES = {
    "e06-no-write-file": "8ba3c8b908bb220685451ac71db5c995aa3a41833f8aa2605533c7e1660c1428",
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
        # E03h qualified the converter; E03i proves real dispatch, not more canary theatre.
        receipt["e03h_transport_gate_prerequisite"] = settings['e03h_gate_passed']
        smoke = output / "smoke"
        smoke.mkdir()
        command = [sys.executable, str(root / "official/probes/e05_compaction_eval.py"),
            "--tasks", str(task_file), "--snapshots-dir", str(data / "snapshots"),
            "--submission-dir", str(root / "submissions" / submission), "--results-dir", str(smoke),
            "--image", tag, "--task-id", task_id,
            "--timeout-seconds", "60", "--max-tool-calls", "60", "--max-time-minutes", "4",
            "--max-turns", "40"]
        save(smoke / "command.json", command)
        env = os.environ.copy()
        env.update(MODEL_PROXY_URL=base, MODEL_PROXY_API_KEY=settings["api_key"],
                   OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                   NO_PROXY=settings["host"], no_proxy=settings["host"])
        receipt["context_management"] = {
            "events_compaction": {"compaction_interval": 5, "overlap_size": 2,
                "token_threshold": 14336, "event_retention_size": 5},
            "context_cache": {"min_tokens": 2048, "ttl_seconds": 1800, "cache_intervals": 10},
        }
        print(f"Launching one E06 no-write-file task with {submission} and qualified context settings.", flush=True)
        with (smoke / "console.log").open("w", encoding="utf-8") as log:
            child = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
            save(output / "linux-process.json", {"pid": child.pid, "process_group": child.pid})
            receipt["agent_invocations"] = 1
            receipt["cli_exit_code"] = wait_owned_child(child, output / 'fatal-contract.json', timeout=450)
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
            terminate_owned_group(child)
        receipt['fatal_signal_observed'] = (output / 'fatal-contract.json').exists()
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




