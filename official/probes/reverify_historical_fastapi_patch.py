"""Re-verify one archived agent patch with the frozen local dev-v2 verifier."""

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
TASK_ID = "fastapi_14356"
SOURCE_RUN = "gguf-bench-neutral-fastapi_14356-r1-20260925t19102900"
PATCH = ROOT / "runs" / SOURCE_RUN / "smoke/patches/fastapi_14356.patch"
PATCH_SHA256 = "329333614b30e9244fb5f35c6051dc6c0966b58d68df285e762e5243637ff330"
IMAGE_TAG = "swebench-sandbox:compat-v1"
IMAGE_ID = "sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d"
ORIGINAL_IMAGE_ID = "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6"
CACHE_TMPDIR = "/tmp/gemma4-compat-v1-20260925"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


async def reverify() -> Path:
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

    if os.environ.get("TMPDIR") != CACHE_TMPDIR:
        raise RuntimeError("Use the frozen FastAPI cache namespace.")
    if not Path("/var/run/docker.sock").is_socket():
        raise RuntimeError("Ubuntu Docker integration is unavailable.")
    plan = json.loads((ROOT / "experiments/campaign-v2/plan.json").read_text())
    dev = ROOT / "benchmarks/dev-v2.json"
    compat = ROOT / "benchmarks/sandbox-compat-v1.json"
    if sha256(dev) != plan["inputs"]["dev_sha256"] or sha256(compat) != plan["inputs"]["sandbox_compat_sha256"]:
        raise RuntimeError("The qualified dev-v2 inputs changed.")
    task_meta = next(item for item in json.loads(dev.read_text())["tasks"] if item["task_id"] == TASK_ID)
    control = ROOT / task_meta["verifier_control_receipt"]
    if sha256(control) != plan["inputs"]["verifier_controls"][TASK_ID]["receipt_sha256"]:
        raise RuntimeError("The frozen control receipt changed.")
    task_file = ROOT / "official/local-compat-bundle/tasks.jsonl"
    if sha256(task_file) != json.loads(dev.read_text())["source_sha256"]:
        raise RuntimeError("The byte-identical official task source changed.")
    if sha256(PATCH) != PATCH_SHA256:
        raise RuntimeError("The historical agent patch changed.")

    client = docker.from_env()
    try:
        if client.images.get(IMAGE_TAG).id != IMAGE_ID:
            raise RuntimeError("The qualified compatibility image changed.")
        containers_before = {item.id for item in client.containers.list(all=True)}
    finally:
        client.close()

    task = next(item for item in load_tasks(task_file) if item.instance_id == TASK_ID)
    data = ROOT / "official/competition"
    snapshot, base, delta = resolve_task_snapshot_paths(data / "snapshots", task.instance_id, task.repo)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / "runs" / f"historical-reverification-{TASK_ID}-{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(filename=output / "verification.log", level=logging.INFO)
    (output / "runner.py").write_bytes(Path(__file__).read_bytes())
    manifest = {
        "task_id": TASK_ID,
        "source_run_id": SOURCE_RUN,
        "source_patch_sha256": PATCH_SHA256,
        "task_source_sha256": sha256(task_file),
        "dev_manifest_sha256": sha256(dev),
        "sandbox_compat_sha256": sha256(compat),
        "image_tag": IMAGE_TAG,
        "image_id": IMAGE_ID,
        "sandbox_profile": task_meta["sandbox_profile"],
        "cache_tmpdir": CACHE_TMPDIR,
        "control_receipt": task_meta["verifier_control_receipt"],
        "control_receipt_sha256": sha256(control),
        "model_requests": 0,
        "historical_adjudication_preserved": True,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    config = EvalConfig(
        tasks_path=task_file, snapshots_dir=data / "snapshots", results_dir=output / "verification",
        submission_dir=ROOT / "submissions/e0-neutral", models=ModelRegistry(),
        image=IMAGE_TAG, sandbox="docker", timeout_seconds=60, max_time_minutes=4,
        max_tool_calls=60, max_turns=40, concurrency=1, display_mode="quiet",
    )
    evaluator = Evaluator(config)
    result = await verify_task(
        evaluator.docker, config, task, snapshot, base_snapshot_path=base,
        patch_path=delta, agent_patch=PATCH.read_text(encoding="utf-8"),
        start_time=time.perf_counter(),
    )
    save_results(EvaluationResult(task_results=[result]), output / "verification")
    client = docker.from_env()
    try:
        containers_remaining = sorted({item.id for item in client.containers.list(all=True)} - containers_before)
        original_preserved = client.images.get("swebench-sandbox:recon").id == ORIGINAL_IMAGE_ID
        compat_preserved = client.images.get(IMAGE_TAG).id == IMAGE_ID
    finally:
        client.close()
    receipt = {
        "task_id": TASK_ID,
        "source_run_id": SOURCE_RUN,
        "kind": "new-verification-of-archived-patch-not-new-agent-run",
        "resolved": result.resolved,
        "test_exit_code": result.test_exit_code,
        "error": result.error,
        "duration_seconds": result.duration_seconds,
        "test_count_mentions": re.findall(
            r"\b\d+ (?:passed|failed|error(?:s)?|skipped|deselected|xfailed|xpassed)\b",
            result.test_output,
        ),
        "collection_failure": bool(re.search(r"ERROR collecting|errors during collection", result.test_output)),
        "new_containers_remaining": containers_remaining,
        "original_image_preserved": original_preserved,
        "compat_image_preserved": compat_preserved,
        "original_adjudication_unchanged": True,
    }
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    if containers_remaining or not original_preserved or not compat_preserved:
        raise RuntimeError(f"Verifier cleanup or image identity failed; inspect {output}")
    print(json.dumps({"receipt": str(output / "receipt.json"), **receipt}, indent=2), flush=True)
    print("The old patch has faced a new measuring stick; the old ledger stays untouched.", flush=True)
    return output


def main() -> None:
    asyncio.run(reverify())


if __name__ == "__main__":
    main()
