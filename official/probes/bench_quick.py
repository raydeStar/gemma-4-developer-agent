"""Run a frozen four-task local sentinel without touching the full campaign ledger."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from bench_campaign import PLAN as FULL_PLAN, RUNNER, SUPERVISOR, validate_plan as validate_full_plan
from bench_ledger import ROOT, build_row, load_manifest, sha256
from gguf_speed_trial import gpu_state


DIRECTORY = ROOT / "experiments/quick-v1"
PLAN = DIRECTORY / "plan.json"
LEDGER = DIRECTORY / "ledger.jsonl"
SCRIPT = Path(__file__).resolve()
TASKS = (
    ("fastapi_14786", 125.297, "PASS"),
    ("rich_4077", 184.970, "PASS"),
    ("fastapi_14482", 220.969, "FAIL"),
    ("rich_3934", 212.330, "FAIL"),
)
WALL_ALLOWANCE_SECONDS = 1200
ADMISSION_MARGIN_SECONDS = 60


def expected_inputs() -> dict:
    """Bind the quick screen to the already frozen local contract."""
    full = validate_full_plan()
    controls = full["inputs"]["verifier_controls"]
    return {
        "full_plan_sha256": sha256(FULL_PLAN),
        "quick_runner_sha256": sha256(SCRIPT),
        "runner_sha256": sha256(RUNNER),
        "supervisor_sha256": sha256(SUPERVISOR),
        "dev_sha256": full["inputs"]["dev_sha256"],
        "sandbox_compat_sha256": full["inputs"]["sandbox_compat_sha256"],
        "qualified_speed_manifest_sha256": full["inputs"]["qualified_speed_manifest_sha256"],
        "neutral_agent_sha256": full["inputs"]["agent_sha256"]["neutral"],
        "verifier_controls": {task: controls[task] for task, _, _ in TASKS},
    }


def expected_schedule(stamp: str) -> list[dict]:
    """Keep outcome-balanced task selection fixed before any new inference."""
    return [
        {
            "sequence": index,
            "task_id": task,
            "historical_full_run_seconds": seconds,
            "original_first_pass_outcome": outcome,
            "run_name": f"gguf-bench-quick-neutral-{task}-r3-{stamp}{index:02d}",
        }
        for index, (task, seconds, outcome) in enumerate(TASKS, start=1)
    ]


def create_plan() -> dict:
    """Create once; a prior plan is never silently replaced."""
    if PLAN.exists():
        raise FileExistsError(f"Quick plan already exists: {PLAN}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S")
    plan = {
        "schema_version": 1,
        "screen_id": "B00-neutral-quick-v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "stamp": stamp,
        "purpose": "Post-outcome regression sentinel; not an unbiased solve-rate estimate.",
        "arm": "neutral",
        "submission": "e0-neutral",
        "experiment_id": "B00-neutral",
        "trial": 3,
        "wall_allowance_seconds": WALL_ALLOWANCE_SECONDS,
        "admission_margin_seconds": ADMISSION_MARGIN_SECONDS,
        "task_budget": {"agent_minutes": 4, "max_tool_calls": 60, "max_turns": 40,
                        "shell_timeout_seconds": 60, "concurrency": 1},
        "inputs": expected_inputs(),
        "schedule": expected_schedule(stamp),
    }
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with PLAN.open("x", encoding="utf-8") as stream:
        json.dump(plan, stream, indent=2)
        stream.write("\n")
    return plan


def validate_plan() -> dict:
    """Fail closed if selection, protocol, or pinned inputs drifted."""
    plan = load_manifest(PLAN)
    expected = {
        "schema_version": 1,
        "screen_id": "B00-neutral-quick-v1",
        "created_at_utc": plan["created_at_utc"],
        "stamp": plan["stamp"],
        "purpose": "Post-outcome regression sentinel; not an unbiased solve-rate estimate.",
        "arm": "neutral", "submission": "e0-neutral", "experiment_id": "B00-neutral",
        "trial": 3, "wall_allowance_seconds": WALL_ALLOWANCE_SECONDS,
        "admission_margin_seconds": ADMISSION_MARGIN_SECONDS,
        "task_budget": {"agent_minutes": 4, "max_tool_calls": 60, "max_turns": 40,
                        "shell_timeout_seconds": 60, "concurrency": 1},
        "inputs": expected_inputs(), "schedule": expected_schedule(plan["stamp"]),
    }
    if plan != expected:
        raise ValueError("Frozen quick plan or one of its inputs changed; stop before GPU work.")
    return plan


def ledger_rows() -> list[dict]:
    """Read only the quick ledger; historical campaign rows never enter this screen."""
    if not LEDGER.is_file():
        return []
    with LEDGER.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    names = [row["run_id"] for row in rows]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate quick-ledger run ID; inspect before continuing.")
    return rows


def add_terminal_run(item: dict, plan: dict) -> dict:
    """Record one completed receipt, including a failed agent run, exactly once."""
    run_dir = ROOT / "runs" / item["run_name"]
    if not (run_dir / "receipt.json").is_file():
        raise RuntimeError(f"Run exists without terminal receipt; inspect before retry: {run_dir}")
    manifest = load_manifest(run_dir / "manifest.json")
    if (manifest.get("task"), manifest.get("experiment_id"), manifest.get("arm"),
            manifest.get("trial"), manifest.get("agent_sha256")) != (
            item["task_id"], plan["experiment_id"], plan["arm"], plan["trial"],
            plan["inputs"]["neutral_agent_sha256"]):
        raise ValueError(f"Quick run manifest does not match frozen plan: {run_dir}")
    row = build_row(run_dir)
    if (row["runner_sha256"] != plan["inputs"]["runner_sha256"] or
            row["supervisor_sha256"] != plan["inputs"]["supervisor_sha256"]):
        raise ValueError(f"Quick run copied scripts differ from frozen plan: {run_dir}")
    receipt = load_manifest(run_dir / "receipt.json")
    official = (receipt.get("wsl") or {}).get("result") or {}
    contract_ok = (receipt.get("outcome") == "one-task-completed" and
                   (receipt.get("wsl") or {}).get("agent_invocations") == 1 and
                   (receipt.get("wsl") or {}).get("wsl_tool_round_trip") is True and
                   official.get("instance_id") == item["task_id"])
    row["screen_id"] = plan["screen_id"]
    row["evaluation_valid"] = contract_ok and not bool(row["infrastructure_error"])
    row["screen_outcome"] = "ERROR" if not row["evaluation_valid"] else row["pass_fail"]
    if item["run_name"] in {entry["run_id"] for entry in ledger_rows()}:
        raise ValueError(f"Quick run is already ledgered: {run_dir}")
    with LEDGER.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    return row


def status(plan: dict) -> dict:
    """Report the frozen panel, without treating unrun cases as failures."""
    rows = {row["run_id"]: row for row in ledger_rows()}
    planned = {item["run_name"] for item in plan["schedule"]}
    if set(rows) - planned:
        raise ValueError("Quick ledger contains a run outside this frozen plan.")
    outcomes = {item["task_id"]: rows[item["run_name"]]["screen_outcome"]
                if item["run_name"] in rows else "NOT_RUN" for item in plan["schedule"]}
    return {
        "screen_id": plan["screen_id"], "outcomes": outcomes,
        "valid_evaluations": sum(value in ("PASS", "FAIL") for value in outcomes.values()),
        "passes": sum(value == "PASS" for value in outcomes.values()),
        "errors": sum(value == "ERROR" for value in outcomes.values()),
        "planned": len(plan["schedule"]),
        "full_run_seconds_sum": round(sum((row.get("full_run_seconds") or 0)
                                          for row in rows.values()), 3),
        "next": next((item["task_id"] for item in plan["schedule"]
                      if item["run_name"] not in rows), None),
        "interpretation": "Regression sentinel only; not an unbiased solve-rate estimate.",
    }


def advance(max_runs: int) -> dict:
    """Admit bounded tasks sequentially and preserve every terminal receipt."""
    if not 1 <= max_runs <= len(TASKS):
        raise ValueError("max-runs must be between 1 and 4.")
    plan = validate_plan()
    processed = []
    rows = {row["run_id"]: row for row in ledger_rows()}
    if set(rows) - {item["run_name"] for item in plan["schedule"]}:
        raise ValueError("Quick ledger contains a run outside this frozen plan.")
    for item in plan["schedule"]:
        name = item["run_name"]
        if name in rows:
            if rows[name]["screen_outcome"] == "ERROR":
                raise RuntimeError(f"Infrastructure error already recorded; inspect before further runs: {name}")
            continue
        run_dir = ROOT / "runs" / name
        if run_dir.exists():
            row = add_terminal_run(item, plan)
            source = "existing-terminal-receipt"
        else:
            used = sum((row.get("full_run_seconds") or 0) for row in rows.values())
            needed = item["historical_full_run_seconds"] + ADMISSION_MARGIN_SECONDS
            if used + needed > WALL_ALLOWANCE_SECONDS:
                return {"state": "admission-budget-exhausted", "processed": processed,
                        "status": status(plan)}
            gpu = gpu_state()
            if gpu["total_mib"] - gpu["used_mib"] < 21500:
                return {"state": "waiting-for-free-gpu", "gpu_state": gpu,
                        "processed": processed, "status": status(plan)}
            command = [sys.executable, str(RUNNER), "--submission", plan["submission"],
                       "--task-id", item["task_id"], "--experiment-id", plan["experiment_id"],
                       "--arm", plan["arm"], "--trial", str(plan["trial"]),
                       "--run-name", name]
            print(f"Starting quick sentinel {item['sequence']}/{len(TASKS)}: {item['task_id']}",
                  flush=True)
            attempt = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%S%fZ")
            launcher_log = DIRECTORY / f"{name}.{attempt}.launcher.log"
            with launcher_log.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps({"command": command, "started_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
                stream.flush()
                result = subprocess.run(command, cwd=ROOT, stdout=stream,
                                        stderr=subprocess.STDOUT, check=False)
                stream.write(json.dumps({"exit_code": result.returncode, "ended_at_utc":
                    datetime.now(timezone.utc).isoformat()}) + "\n")
            if not run_dir.exists() or not (run_dir / "receipt.json").is_file():
                raise RuntimeError(f"Launcher ended without a terminal receipt; inspect: {launcher_log}")
            row = add_terminal_run(item, plan)
            source = "new-run"
        rows[name] = row
        processed.append({"task_id": item["task_id"], "run_id": name,
                          "source": source, "outcome": row["screen_outcome"],
                          "full_run_seconds": row["full_run_seconds"]})
        print(json.dumps(processed[-1]), flush=True)
        if row["screen_outcome"] == "ERROR":
            raise RuntimeError(f"Infrastructure error stopped the quick screen: {name}")
        if len(processed) >= max_runs:
            break
    return {"state": "complete" if len(rows) == len(TASKS) else "partial",
            "processed": processed, "status": status(plan)}


def main() -> None:
    """Expose explicit, auditable preparation and execution steps."""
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
        result = status(validate_plan())
    else:
        result = advance(args.max_runs)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
