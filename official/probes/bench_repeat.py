"""Freeze and run a small, serialized stability check after the first B00/E01 slice."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from bench_campaign import AGENTS, EXPERIMENTS, RUNNER, inputs as base_inputs, validate_plan
from bench_ledger import ROOT, existing_rows, ingest, sha256, validate_slice
from gguf_speed_trial import gpu_state


CAMPAIGN = ROOT / "experiments/repeat-v3"
PLAN = CAMPAIGN / "plan.json"
BASE_ANALYSIS = ROOT / "experiments/campaign-v2/analysis.json"
PATCH_AUDIT = ROOT / "experiments/patch-audit-v2.json"
ADJUDICATIONS = ROOT / "experiments/adjudications.jsonl"
PREDECESSOR_PLAN = ROOT / "experiments/repeat-v2/plan.json"
PREDECESSOR_RUN = "gguf-bench-repeat-v2-capped-rich_4077-r2-20260925t21240300"
PREDECESSOR_RECEIPT = ROOT / "runs" / PREDECESSOR_RUN / "receipt.json"

# Chosen after all 20 first-pass results, before any repeat inference.
# Reverse each task's initial arm order to reduce simple order confounding.
TASKS = (
    ("rich_4077", ("capped", "neutral"), "Only first-pass solve split: neutral PASS, capped FAIL."),
    ("rich_4006", ("neutral", "capped"), "Both failed differently; capped hit output limit and malformed tool JSON."),
    ("fastapi_12942", ("capped", "neutral"), "Both passed, but capped filled context and needed three nudges."),
)


def schedule(stamp: str) -> list[dict]:
    items = []
    for task_id, arms, rationale in TASKS:
        for arm in arms:
            run_name = (PREDECESSOR_RUN if not items else
                        f"gguf-bench-repeat-v3-{arm}-{task_id}-r2-{stamp}{len(items):02d}")
            items.append({"sequence": len(items) + 1, "task_id": task_id, "arm": arm,
                          "experiment_id": EXPERIMENTS[arm], "trial": 2,
                          "selection_rationale": rationale,
                          "run_name": run_name})
    return items


def inputs() -> dict:
    return {"base_campaign_plan_sha256": sha256(ROOT / "experiments/campaign-v2/plan.json"),
            "base_campaign_analysis_sha256": sha256(BASE_ANALYSIS),
            "base_patch_audit_sha256": sha256(PATCH_AUDIT),
            "adjudications_sha256": sha256(ADJUDICATIONS),
            "predecessor_plan_sha256": sha256(PREDECESSOR_PLAN),
            "predecessor_receipt_sha256": sha256(PREDECESSOR_RECEIPT),
            "repeat_runner_sha256": sha256(Path(__file__)),
            "base_inputs": base_inputs()}


def create_plan() -> dict:
    validate_plan()
    validate_slice()
    if PLAN.exists():
        raise FileExistsError("Repeat plan already exists; resume it instead of changing selection.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S")
    plan = {"schema_version": 3, "campaign_id": "B00-E01-repeat-v3",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "selection_boundary": "All 20 first-pass dev-v2 runs complete. repeat-v1 failed naming preflight; repeat-v2 completed and ingested its first run but stopped on a post-ingest reporting bug. This plan includes that immutable predecessor once, with the same selected tasks and order; no holdout or reference patch used.",
            "status": "frozen", "stamp": stamp, "task_count": len(TASKS),
            "run_count": 2 * len(TASKS), "schedule_rule": "Adjacent pairs; reverse original first-arm order.",
            "inputs": inputs(), "schedule": schedule(stamp)}
    CAMPAIGN.mkdir(parents=True, exist_ok=True)
    with PLAN.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(plan, indent=2) + "\n")
    return plan


def check_plan() -> dict:
    validate_plan()
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan["inputs"] != inputs() or plan["schedule"] != schedule(plan["stamp"]):
        raise ValueError("Frozen repeat plan or inputs changed; stop before GPU work.")
    if plan["run_count"] != 6 or plan["task_count"] != 3:
        raise ValueError("Unexpected repeat dimensions.")
    return plan


def advance(max_runs: int) -> dict:
    if max_runs < 1:
        raise ValueError("max-runs must be positive.")
    plan = check_plan()
    completed = {row["run_id"]: row for row in existing_rows()}
    processed = []
    for item in plan["schedule"]:
        run_name = item["run_name"]
        if run_name in completed:
            continue
        run_dir = ROOT / "runs" / run_name
        if run_dir.exists():
            if not (run_dir / "receipt.json").is_file():
                raise RuntimeError(f"Existing run has no terminal receipt; inspect before retry: {run_name}")
            row = ingest(run_dir)
            completed[run_name] = row
            processed.append({"run_id": run_name, "source": "existing-terminal-receipt",
                              "result": row["pass_fail"]})
        else:
            gpu = gpu_state()
            if gpu["total_mib"] - gpu["used_mib"] < 21500:
                return {"campaign_id": plan["campaign_id"], "processed_this_call": processed,
                        "ledgered": sum(entry["run_name"] in completed for entry in plan["schedule"]),
                        "planned": plan["run_count"], "state": "waiting-for-free-gpu",
                        "next_run": run_name, "gpu_state": gpu}
            agent = "e0-neutral" if item["arm"] == "neutral" else "e1-output-cap"
            command = [sys.executable, str(RUNNER), "--submission", agent,
                       "--task-id", item["task_id"], "--experiment-id", item["experiment_id"],
                       "--arm", item["arm"], "--trial", "2", "--run-name", run_name]
            print(f"Starting repeat {item['sequence']}/{plan['run_count']}: {item['task_id']} {item['arm']}", flush=True)
            launcher_log = CAMPAIGN / f"{run_name}.launcher.log"
            with launcher_log.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps({"command": command, "started_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
                stream.flush()
                result = subprocess.run(command, cwd=ROOT, stdout=stream,
                                        stderr=subprocess.STDOUT, check=False)
                stream.write(json.dumps({"exit_code": result.returncode, "ended_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
            if not (run_dir / "receipt.json").is_file():
                raise RuntimeError(f"Launcher ended without a run receipt: {run_name}")
            row = ingest(run_dir)
            completed[run_name] = row
            processed.append({"run_id": run_name, "source": "new-run",
                              "launcher_exit_code": result.returncode,
                              "result": row["pass_fail"],
                              "failure_category": row.get("adjudicated_category") or row["failure_category"],
                              "task_seconds": row["wall_clock_seconds"]})
            print(json.dumps(processed[-1]), flush=True)
            if row["infrastructure_error"]:
                raise RuntimeError(f"Infrastructure failure stopped repeat campaign: {run_name}")
        if len(processed) >= max_runs:
            break
    return {"campaign_id": plan["campaign_id"], "processed_this_call": processed,
            "ledgered": sum(entry["run_name"] in completed for entry in plan["schedule"]),
            "planned": plan["run_count"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    commands.add_parser("status")
    run = commands.add_parser("run")
    run.add_argument("--max-runs", type=int, default=1)
    args = parser.parse_args()
    if args.command == "plan":
        result = create_plan()
    elif args.command == "status":
        plan = check_plan()
        ledgered = {row["run_id"] for row in existing_rows()}
        result = {"campaign_id": plan["campaign_id"], "planned": plan["run_count"],
                  "ledgered": sum(entry["run_name"] in ledgered for entry in plan["schedule"]),
                  "next": next((entry for entry in plan["schedule"] if
                                entry["run_name"] not in ledgered), None)}
    else:
        result = advance(args.max_runs)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
