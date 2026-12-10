"""Freeze and advance one serialized B00/E01 development campaign."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from bench_ledger import COMPAT, DEV, HOLDOUT, LEDGER, ROOT, existing_rows, ingest, load_manifest, sha256, validate_slice
from gguf_speed_trial import gpu_state


CAMPAIGN = ROOT / "experiments/campaign-v2"
PLAN = CAMPAIGN / "plan.json"
HALT = CAMPAIGN / "halt.json"
RUNNER = ROOT / "official/probes/gguf_harness_smoke.py"
SUPERVISOR = ROOT / "official/probes/gguf_smoke_wsl.py"
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z/manifest.json"
AGENTS = {"neutral": ROOT / "submissions/e0-neutral/agent.yaml",
          "capped": ROOT / "submissions/e1-output-cap/agent.yaml"}
EXPERIMENTS = {"neutral": "B00-neutral", "capped": "E01-output-cap"}


def expected_schedule(stamp: str) -> list[dict]:
    dev = load_manifest(DEV)
    schedule = []
    for task_index, item in enumerate(dev["tasks"]):
        arms = ("neutral", "capped") if task_index % 2 == 0 else ("capped", "neutral")
        for arm in arms:
            serial = len(schedule)
            run_name = f"gguf-bench-v2-{arm}-{item['task_id']}-r1-{stamp}{serial:02d}"
            schedule.append({"sequence": serial + 1, "task_id": item["task_id"],
                             "arm": arm, "experiment_id": EXPERIMENTS[arm],
                             "trial": 1, "run_name": run_name})
    return schedule


def inputs() -> dict:
    controls = {}
    for item in load_manifest(DEV)["tasks"]:
        receipt = ROOT / item["verifier_control_receipt"]
        controls[item["task_id"]] = {"receipt_sha256": sha256(receipt),
                                     "manifest_sha256": sha256(receipt.parent / "manifest.json")}
    return {"dev_sha256": sha256(DEV), "holdout_sha256": sha256(HOLDOUT),
            "sandbox_compat_sha256": sha256(COMPAT),
            "runner_sha256": sha256(RUNNER), "supervisor_sha256": sha256(SUPERVISOR),
            "qualified_speed_manifest_sha256": sha256(QUALIFIED),
            "agent_sha256": {arm: sha256(path) for arm, path in AGENTS.items()},
            "verifier_controls": controls}


def create_plan() -> dict:
    validate_slice()
    if PLAN.exists():
        raise FileExistsError("Campaign plan already exists. Resume it; do not overwrite frozen order.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S")
    schedule = expected_schedule(stamp)
    plan = {"schema_version": 2, "campaign_id": "B00-E01-dev-v2", "created_at_utc":
            datetime.now(timezone.utc).isoformat(), "stamp": stamp, "status": "frozen",
            "task_count": len(load_manifest(DEV)["tasks"]), "run_count": len(schedule),
            "schedule_rule": "Alternate first arm by task index; run both arms adjacent for each task.",
            "task_budget": {"agent_minutes": 4, "max_tool_calls": 60, "max_turns": 40,
                            "shell_timeout_seconds": 60, "concurrency": 1},
            "inputs": inputs(), "schedule": schedule}
    CAMPAIGN.mkdir(parents=True, exist_ok=True)
    with PLAN.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(plan, indent=2) + "\n")
    return plan


def validate_plan() -> dict:
    validate_slice()
    plan = load_manifest(PLAN)
    if plan["inputs"] != inputs() or plan["schedule"] != expected_schedule(plan["stamp"]):
        raise ValueError("Frozen campaign plan or its inputs changed; stop before GPU work.")
    if plan["run_count"] != 20 or plan["task_count"] != 10:
        raise ValueError("Unexpected campaign dimensions.")
    return plan


def advance(max_runs: int) -> dict:
    if max_runs < 1:
        raise ValueError("max-runs must be positive.")
    plan = validate_plan()
    if HALT.is_file():
        raise RuntimeError(f"Campaign halted for environment qualification: {HALT}")
    completed = {row["run_id"]: row for row in existing_rows()}
    launched = []
    for item in plan["schedule"]:
        run_name = item["run_name"]
        if run_name in completed:
            continue
        run_dir = ROOT / "runs" / run_name
        if run_dir.exists():
            if not (run_dir / "receipt.json").is_file():
                raise RuntimeError(f"Run exists without terminal receipt; inspect before retry: {run_name}")
            row = ingest(run_dir)
            completed[run_name] = row
            launched.append({"run_id": run_name, "source": "existing-terminal-receipt",
                             "result": row["pass_fail"]})
        else:
            gpu = gpu_state()
            if gpu["total_mib"] - gpu["used_mib"] < 21500:
                return {"campaign_id": plan["campaign_id"], "processed_this_call": launched,
                        "ledgered_plan_runs": sum(entry["run_name"] in completed for entry in plan["schedule"]),
                        "planned_runs": plan["run_count"], "state": "waiting-for-free-gpu",
                        "next_run": run_name, "gpu_state": gpu}
            agent = "e0-neutral" if item["arm"] == "neutral" else "e1-output-cap"
            command = [sys.executable, str(RUNNER), "--submission", agent,
                       "--task-id", item["task_id"], "--experiment-id", item["experiment_id"],
                       "--arm", item["arm"], "--trial", str(item["trial"]),
                       "--run-name", run_name]
            print(f"Starting {item['sequence']}/{plan['run_count']}: {item['task_id']} {item['arm']}", flush=True)
            attempt = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S%f")
            launcher_log = CAMPAIGN / f"{run_name}.{attempt}.launcher.log"
            with launcher_log.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps({"command": command, "started_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
                stream.flush()
                result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                        check=False)
                stream.write(json.dumps({"exit_code": result.returncode, "ended_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
            if not (run_dir / "receipt.json").is_file():
                raise RuntimeError(f"Launcher ended without a run receipt: {run_name}")
            row = ingest(run_dir)
            completed[run_name] = row
            launched.append({"run_id": run_name, "source": "new-run", "launcher_exit_code":
                             result.returncode, "result": row["pass_fail"],
                             "failure_category": row["failure_category"],
                             "task_seconds": row["wall_clock_seconds"]})
            print(json.dumps(launched[-1]), flush=True)
            if row["infrastructure_error"]:
                raise RuntimeError(f"Infrastructure failure stopped campaign after preserving: {run_name}")
        if len(launched) >= max_runs:
            break
    return {"campaign_id": plan["campaign_id"], "processed_this_call": launched,
            "ledgered_plan_runs": sum(item["run_name"] in completed for item in plan["schedule"]),
            "planned_runs": plan["run_count"]}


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
        plan = validate_plan()
        ledgered = {row["run_id"] for row in existing_rows()}
        result = {"campaign_id": plan["campaign_id"], "planned": plan["run_count"],
                  "ledgered": sum(item["run_name"] in ledgered for item in plan["schedule"]),
                  "next": next((item for item in plan["schedule"] if item["run_name"] not in ledgered), None)}
    else:
        result = advance(args.max_runs)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
