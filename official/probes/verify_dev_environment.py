"""Qualify a frozen development task's local verifier without model inference."""

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import time


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "official/competition"
TASKS_SHA = "e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6"
IMAGE = "swebench-sandbox:compat-v1"
IMAGE_ID = "sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d"
CACHE_TMPDIR = {
    "fastapi/fastapi": "/tmp/gemma4-compat-v1-20260925",
    "other": "/tmp/gemma4-standard-v1-20260925",
}


async def qualify(task_id: str) -> dict:
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    from adk_submission import ModelRegistry
    import docker
    from swegemma.config import EvalConfig
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.evaluate import Evaluator
    from swegemma.harness.verification import verify_task
    from swegemma.models import EvaluationResult, load_tasks
    from swegemma.results import save_results

    dev = json.loads((ROOT / "benchmarks/dev-v1.json").read_text(encoding="utf-8"))
    candidates = json.loads((ROOT / "benchmarks/candidates-v2.json").read_text(encoding="utf-8"))
    if candidates["source_sha256"] != TASKS_SHA:
        raise RuntimeError("Candidate source identity changed.")
    task_meta = next((item for item in dev["tasks"] + candidates["candidates"]
                      if item["task_id"] == task_id), None)
    if task_meta is None:
        raise ValueError("Only frozen development or predeclared CPU candidates may be qualified here.")
    fastapi_profile = task_meta["repository"] == "fastapi/fastapi"
    task_file = (ROOT / "official/local-compat-bundle/tasks.jsonl" if fastapi_profile
                 else DATA / "tasks.jsonl")
    cache_tmpdir = CACHE_TMPDIR["fastapi/fastapi" if fastapi_profile else "other"]
    if os.environ.get("TMPDIR") != cache_tmpdir:
        raise RuntimeError("Use the repo-specific TMPDIR; the harness tar cache is not wheelhouse-keyed.")
    with task_file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != TASKS_SHA:
            raise RuntimeError("Official task source changed.")
    if not Path("/var/run/docker.sock").is_socket():
        raise RuntimeError("Ubuntu Docker integration is unavailable.")
    client = docker.from_env()
    try:
        if client.images.get(IMAGE).id != IMAGE_ID:
            raise RuntimeError("Local compatibility image changed; do not run controls.")
        containers_before = {item.id for item in client.containers.list(all=True)}
    finally:
        client.close()

    task = next(item for item in load_tasks(task_file) if item.instance_id == task_id)
    if not task.patch.strip() or not task.test_patch.strip():
        raise RuntimeError("Reference or test patch absent; cannot qualify verifier.")
    snapshot, base, delta = resolve_task_snapshot_paths(DATA / "snapshots", task.instance_id, task.repo)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / f"dev-verifier-{task_id}-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(filename=output / "controls.log", level=logging.INFO)
    manifest = {"task_id": task_id, "tasks_sha256": TASKS_SHA, "image": IMAGE,
                "image_id": IMAGE_ID, "model_requests": 0,
                "wheel_source": ("official/local-compat-bundle/wheels (FastAPI curated overlay)"
                                 if fastapi_profile else "official/competition/wheels (unaltered)"),
                "cache_tmpdir": cache_tmpdir,
                "source": "official public development task and supplied reference/test patches",
                "boundary": "Evaluator-side controls only; reference patch is never shown to an agent.",
                "containers_before": sorted(containers_before),
                "started_at_utc": datetime.now(timezone.utc).isoformat()}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    print(f"Private verifier receipts: {output}", flush=True)
    observed = {}
    for label, patch in (("unchanged", ""), ("reference", task.patch)):
        config = EvalConfig(
            tasks_path=task_file, snapshots_dir=DATA / "snapshots", results_dir=output / label,
            submission_dir=ROOT / "submissions/e0-neutral", models=ModelRegistry(),
            image=IMAGE, sandbox="docker", timeout_seconds=60, max_time_minutes=4,
            max_tool_calls=60, max_turns=40, concurrency=1, display_mode="quiet",
        )
        evaluator = Evaluator(config)
        result = await verify_task(evaluator.docker, config, task, snapshot,
                                   base_snapshot_path=base, patch_path=delta,
                                   agent_patch=patch, start_time=time.perf_counter())
        save_results(EvaluationResult(task_results=[result]), output / label)
        counts = re.findall(r"\b\d+ (?:passed|failed|error(?:s)?|skipped|deselected|xfailed|xpassed)\b",
                            result.test_output)
        observed[label] = {"resolved": result.resolved, "test_exit_code": result.test_exit_code,
                           "error": result.error, "duration_seconds": result.duration_seconds,
                           "test_count_mentions": counts}
        print(json.dumps({label: observed[label]}), flush=True)
    assertion_negative = (observed["unchanged"]["test_exit_code"] == 1 and
                          any("failed" in count for count in observed["unchanged"]["test_count_mentions"]))
    # Termination bugs may prove themselves by hanging; only these predeclared tasks get that exception.
    timeout_negative = task_id in {"rich_4006", "rich_3772"} and observed["unchanged"]["test_exit_code"] == 124
    observed["negative_control_kind"] = ("assertion-failure" if assertion_negative else
                                         "known-infinite-loop-timeout" if timeout_negative else "invalid")
    valid = (not observed["unchanged"]["resolved"] and
             not observed["unchanged"]["error"] and
             (assertion_negative or timeout_negative) and
             observed["reference"]["resolved"] and
             any("passed" in count for count in observed["reference"]["test_count_mentions"]))
    observed["qualified"] = valid
    client = docker.from_env()
    try:
        observed["new_containers_remaining"] = sorted(
            {item.id for item in client.containers.list(all=True)} - containers_before)
        observed["original_image_preserved"] = client.images.get("swebench-sandbox:recon").id == (
            "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6")
    finally:
        client.close()
    (output / "receipt.json").write_text(json.dumps(observed, indent=2), encoding="utf-8")
    if not valid or observed["new_containers_remaining"] or not observed["original_image_preserved"]:
        raise RuntimeError("Verifier controls failed; preserve receipts and keep the GPU campaign halted.")
    print("Unchanged failed and reference passed. The measuring stick has stopped wobbling.", flush=True)
    return observed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    args = parser.parse_args()
    asyncio.run(qualify(args.task_id))


if __name__ == "__main__":
    main()
