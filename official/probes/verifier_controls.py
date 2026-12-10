"""Run the frozen smoke task's unchanged/reference controls without model calls."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import time


async def main():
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

    if not Path("/var/run/docker.sock").is_socket():
        raise SystemExit("Ubuntu Docker integration is unavailable; no control was run.")
    root = Path(__file__).resolve().parents[2]
    data = root / "official/competition"
    task_file = data / "tasks.jsonl"
    expected_tasks_hash = "e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6"
    if hashlib.sha256(task_file.read_bytes()).hexdigest() != expected_tasks_hash:
        raise SystemExit("Task bundle changed; freeze a new qualification plan first.")
    client = docker.from_env()
    image = client.images.get("swebench-sandbox:recon")
    expected_image = "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6"
    if image.id != expected_image:
        raise SystemExit("Sandbox image changed; reconcile its identity before running controls.")
    client.close()
    task = next(item for item in load_tasks(task_file) if item.instance_id == "rich_3894")
    if not task.patch.strip() or not task.test_patch.strip():
        raise SystemExit("Missing public reference/test patch; no control was run.")
    snapshot, base, delta = resolve_task_snapshot_paths(data / "snapshots", task.instance_id, task.repo)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = root / "runs" / f"verifier-controls-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(filename=output / "controls.log", level=logging.INFO)
    manifest = {
        "task_id": task.instance_id, "tasks_sha256": expected_tasks_hash, "image_id": image.id,
        "command_timeout_seconds": 60, "model_requests": 0,
        "success_criterion": "Unchanged code genuinely fails behavioral tests; supplied reference passes real nonempty tests.",
        "scope": "Evaluator-side qualification; reference/test patches are never supplied to an agent.",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Private evaluator receipts: {output}", flush=True)
    observed = {}
    for label, patch in (("unchanged", ""), ("reference", task.patch)):
        config = EvalConfig(
            tasks_path=task_file, snapshots_dir=data / "snapshots", results_dir=output / label,
            submission_dir=root / "submissions/e0-neutral", models=ModelRegistry(),
            image="swebench-sandbox:recon", sandbox="docker", timeout_seconds=60,
            max_time_minutes=4, max_tool_calls=60, max_turns=40, concurrency=1, display_mode="quiet",
        )
        evaluator = Evaluator(config)
        result = await verify_task(
            evaluator.docker, config, task, snapshot, base_snapshot_path=base,
            patch_path=delta, agent_patch=patch, start_time=time.perf_counter(),
        )
        save_results(EvaluationResult(task_results=[result]), output / label)
        counts = re.findall(r"\b\d+ (?:passed|failed|error(?:s)?|skipped|deselected|xfailed|xpassed)\b", result.test_output)
        observed[label] = {
            "resolved": result.resolved, "test_exit_code": result.test_exit_code,
            "error": result.error, "duration_seconds": result.duration_seconds, "test_count_mentions": counts,
        }
        print(json.dumps({label: observed[label]}), flush=True)
    (output / "receipt.json").write_text(json.dumps(observed, indent=2), encoding="utf-8")
    valid = (not observed["unchanged"]["resolved"] and observed["unchanged"]["test_exit_code"] == 1
             and not observed["unchanged"]["error"] and observed["reference"]["resolved"]
             and any("failed" in item for item in observed["unchanged"]["test_count_mentions"]))
    if not valid:
        raise SystemExit("Control qualification failed. Preserve the evidence; do not optimize the agent.")
    print("Expected fail/pass control pair observed. The measuring stick has earned its first mark.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
