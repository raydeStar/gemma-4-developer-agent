"""Validate the frozen task slice and turn official run artifacts into an auditable ledger."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "official/competition/tasks.jsonl"
DEV = ROOT / "benchmarks/dev-v2.json"
HOLDOUT = ROOT / "benchmarks/holdout-v1.json"
COMPAT = ROOT / "benchmarks/sandbox-compat-v1.json"
LEDGER = ROOT / "experiments/ledger.jsonl"
ADJUDICATIONS = ROOT / "experiments/adjudications.jsonl"
TRAJECTORIES = ROOT / "trajectories"
TEST_COMMAND = re.compile(r"(?:^|[\s;&|])(?:python(?:3)?\s+-m\s+)?(?:pytest|unittest|tox|nox|npm\s+test|make\s+test)(?:\s|$)")
TEST_COUNT = re.compile(r"(\d+)\s+(passed|failed|skipped|error|errors)")
PATCH_FILE = re.compile(r"^diff --git a/(.+?) b/(.+?)$", re.MULTILINE)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_slice() -> dict:
    dev = load_manifest(DEV)
    holdout = load_manifest(HOLDOUT)
    compat = load_manifest(COMPAT)
    actual_sha = sha256(DATA)
    if dev["source_sha256"] != actual_sha or holdout["source_sha256"] != actual_sha:
        raise ValueError("The frozen task source hash no longer matches.")
    if not 8 <= len(dev["tasks"]) <= 12 or len(holdout["tasks"]) < 3:
        raise ValueError("Development or holdout set size violates the declaration.")
    ids = [row["task_id"] for row in dev["tasks"] + holdout["tasks"]]
    if len(ids) != len(set(ids)) or "rich_3894" in ids:
        raise ValueError("Sets overlap or include the previously inspected calibration task.")
    if compat["derived_image_id"] != dev["local_sandbox_image_id"]:
        raise ValueError("Qualified sandbox image binding changed.")
    for profile in compat["profiles"].values():
        if sha256(ROOT / profile["tasks_path"]) != actual_sha:
            raise ValueError("Sandbox profile task source changed.")
        if len(list((ROOT / profile["wheel_dir"]).glob("*.whl"))) != profile["wheel_count"]:
            raise ValueError("Sandbox profile wheel count changed.")
    for filename, digest in compat["local_wheel_sha256"].items():
        path = ROOT / compat["profiles"]["fastapi-curated-v1"]["wheel_dir"] / filename
        if sha256(path) != digest:
            raise ValueError(f"Local compatibility wheel changed: {filename}")
    wanted = set(ids)
    source_rows = {}
    with DATA.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["instance_id"] in wanted:
                # Never retain or print the reference patch or test patch content.
                source_rows[row["instance_id"]] = (row["repo"], bool(row.get("test_patch")))
    for item in dev["tasks"] + holdout["tasks"]:
        task_id = item["task_id"]
        if source_rows.get(task_id) != (item["repository"], True):
            raise ValueError(f"Task metadata or verifier declaration changed: {task_id}")
        snapshot = ROOT / "official/competition/snapshots" / f"{task_id}.tgz"
        if not snapshot.is_file():
            raise ValueError(f"Missing snapshot: {task_id}")
        mib = snapshot.stat().st_size / (1024 * 1024)
        if abs(mib - item["snapshot_archive_mib"]) > 0.11:
            raise ValueError(f"Snapshot size changed: {task_id}")
        if item in dev["tasks"]:
            receipt_path = ROOT / item["verifier_control_receipt"]
            if not receipt_path.is_file() or receipt_path.parent.parent != ROOT / "runs":
                raise ValueError(f"Missing or misplaced verifier qualification: {task_id}")
            control = load_manifest(receipt_path)
            control_manifest = load_manifest(receipt_path.parent / "manifest.json")
            if (not control["qualified"] or control["unchanged"]["resolved"] or
                    not control["reference"]["resolved"] or
                    control["reference"]["test_exit_code"] != 0 or
                    control["unchanged"]["test_exit_code"] not in (1, 124) or
                    control_manifest["task_id"] != task_id or
                    control_manifest["image_id"] != dev["local_sandbox_image_id"]):
                raise ValueError(f"Verifier control pair is not qualified: {task_id}")
    return {"development_tasks": len(dev["tasks"]), "holdout_tasks": len(holdout["tasks"]),
            "repositories": dict(Counter(row["repository"] for row in dev["tasks"])),
            "task_source_sha256": actual_sha}


def git_identity() -> dict:
    command = ["git", "rev-parse", "--verify", "HEAD"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode == 0:
        return {"git_commit": result.stdout.strip(), "git_state": "commit-present"}
    return {"git_commit": None, "git_state": "unborn-branch; use artifact SHA-256 identities"}


def trace_facts(trace: dict) -> dict:
    steps = trace.get("steps", [])
    metrics = trace.get("final_metrics") or {}
    tools = []
    tests = []
    incomplete = 0
    for step in steps:
        calls = step.get("tool_calls") or []
        for call in calls:
            name = call.get("function_name", "unknown")
            tools.append(name)
            arguments = call.get("arguments") or {}
            if name == "run_command":
                command = arguments.get("command")
                if isinstance(command, str) and TEST_COMMAND.search(command):
                    tests.append(command)
        if calls and step.get("observation") is None:
            incomplete += len(calls)
    responses = [step for step in steps if step.get("metrics") and step.get("source") == "agent"]
    longest = max((int(step["metrics"].get("completion_tokens") or 0) for step in responses), default=0)
    events = [step.get("extra", {}).get("event_type") for step in steps]
    return {"prompt_tokens": metrics.get("total_prompt_tokens"),
            "cached_prompt_tokens": metrics.get("total_cached_tokens"),
            "completion_tokens": metrics.get("total_completion_tokens"),
            "longest_response_tokens": longest,
            "model_calls_from_trace": sum(int(step.get("llm_call_count") or 0) for step in responses),
            "tool_call_breakdown": dict(Counter(tools)),
            "actual_tool_events": len(tools),
            "tests_invoked": tests,
            "continuation_events": sum(event == "continuation_nudge" for event in events),
            "recovery_event_types": dict(Counter(event for event in events if event and
                ("nudge" in event or "recover" in event or "retry" in event))),
            "incomplete_tool_cycles": incomplete}


def verifier_counts(path: Path) -> dict:
    if not path.is_file():
        return {}
    content = path.read_text(encoding="utf-8", errors="replace")
    counts = {}
    for match in TEST_COUNT.finditer(content):
        counts[match.group(2)] = int(match.group(1))
    return counts


def classify(row: dict) -> str:
    if row["pass_fail"] == "PASS":
        return "none"
    if row.get("infrastructure_error"):
        return "infrastructure-or-contract-failure"
    error = str(row.get("task_error") or "").lower()
    if "timeout" in error or "time limit" in error:
        return "time-budget-exhaustion"
    if not row["patch_generated"]:
        return "no-patch-produced"
    if row["verifier_exit_code"] not in (None, 0):
        return "verifier-failure-needs-trace-review"
    return "unresolved-needs-trace-review"


CALIBRATION = {
    "gguf-smoke-20260925T182020781393Z": "neutral",
    "gguf-output-cap-20260925T183540969763Z": "capped",
}


def build_row(run_dir: Path) -> dict:
    run_dir = run_dir.resolve()
    if run_dir.parent != ROOT / "runs" or not run_dir.is_dir():
        raise ValueError("Run directory must be a direct child of this workspace's runs directory.")
    manifest = load_manifest(run_dir / "manifest.json")
    receipt = load_manifest(run_dir / "receipt.json")
    task_id = manifest["task"]
    experiment_id = manifest.get("experiment_id")
    calibration_arm = CALIBRATION.get(run_dir.name)
    if not experiment_id and calibration_arm:
        experiment_id = "CAL-rich3894"
    if not experiment_id:
        raise ValueError("A benchmark run must declare experiment_id before execution.")
    smoke = run_dir / "smoke"
    trace_path = smoke / "traces" / f"trace_{task_id}.json"
    patch_path = smoke / "patches" / f"{task_id}.patch"
    test_path = smoke / "test_outputs" / f"{task_id}.log"
    result = (receipt.get("wsl") or {}).get("result") or {}
    trace = load_manifest(trace_path) if trace_path.is_file() else {}
    patch = patch_path.read_text(encoding="utf-8", errors="replace") if patch_path.is_file() else ""
    facts = trace_facts(trace)
    passed = result.get("resolved") is True and result.get("test_exit_code") == 0
    if passed and (not test_path.is_file() or not patch.strip()):
        raise ValueError("Official success lacks its verifier log or submitted patch.")
    identity = git_identity()
    preflight = load_manifest(run_dir / "wsl-preflight.json") if (run_dir / "wsl-preflight.json").is_file() else {}
    row = {"schema_version": 1, "run_id": run_dir.name,
           "experiment_id": experiment_id, "arm": manifest.get("arm") or calibration_arm,
           "trial": manifest.get("trial") or (1 if calibration_arm else None),
           "timestamp_utc": manifest.get("started_at_utc") or
                (datetime.strptime(run_dir.name.rsplit("-", 1)[-1], "%Y%m%dT%H%M%S%fZ")
                 .replace(tzinfo=timezone.utc).isoformat() if calibration_arm else None),
           **identity,
           "runner_sha256": sha256(run_dir / "gguf_harness_smoke.py"),
           "supervisor_sha256": sha256(run_dir / "gguf_smoke_wsl.py"),
           "agent_config_sha256": manifest.get("agent_sha256") or preflight.get("agent_sha256"),
           "model_runtime_profile": manifest["profile"],
           "model_artifact_sha256": manifest["artifact_sha256"],
           "task_source_sha256": preflight.get("tasks_sha256"),
           "task_id": task_id, "random_seed": manifest.get("seed"),
           "wall_clock_seconds": result.get("duration_seconds"),
           "full_run_seconds": receipt.get("elapsed_seconds"),
           "model_calls": result.get("total_llm_calls"),
           "budgeted_tool_calls": result.get("tool_calls"),
           **facts,
           "patch_generated": bool(patch.strip()),
           "patch_bytes": result.get("agent_patch_size"),
           "files_modified": sorted({match.group(2) for match in PATCH_FILE.finditer(patch)}),
           "verifier_exit_code": result.get("test_exit_code"),
           "verifier_counts": verifier_counts(test_path),
           "verifier_resolved": result.get("resolved"),
           "pass_fail": "PASS" if passed else "FAIL",
           "task_error": result.get("error"),
           "infrastructure_error": receipt.get("error") or (receipt.get("wsl") or {}).get("error"),
           "trace_path": str(trace_path.relative_to(ROOT)) if trace_path.is_file() else None,
           "patch_path": str(patch_path.relative_to(ROOT)) if patch_path.is_file() else None,
           "verifier_log_path": str(test_path.relative_to(ROOT)) if test_path.is_file() else None,
           "receipt_path": str((run_dir / "receipt.json").relative_to(ROOT))}
    row["failure_category"] = classify(row)
    return row


def existing_rows() -> list[dict]:
    if not LEDGER.is_file():
        return []
    with LEDGER.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    adjudications = {}
    if ADJUDICATIONS.is_file():
        with ADJUDICATIONS.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    event = json.loads(line)
                    if event["run_id"] in adjudications:
                        raise ValueError(f"Conflicting adjudications: {event['run_id']}")
                    adjudications[event["run_id"]] = event
    unknown = set(adjudications) - {row["run_id"] for row in rows}
    if unknown:
        raise ValueError(f"Adjudication refers to unknown run: {sorted(unknown)}")
    for row in rows:
        event = adjudications.get(row["run_id"])
        row["evaluation_valid"] = event["evaluation_valid"] if event else not bool(row["infrastructure_error"])
        row["adjudicated_category"] = event["adjudicated_category"] if event else None
        row["adjudication_reason"] = event["reason"] if event else None
    return rows


def preserve_trajectory(row: dict) -> None:
    if row["pass_fail"] == "PASS" and row["continuation_events"]:
        category = "recovered"
    elif row["pass_fail"] == "PASS":
        category = "successful"
    elif row["longest_response_tokens"] >= 8000:
        category = "pathological"
    else:
        category = "failed"
    target = TRAJECTORIES / category / row["run_id"]
    if target.exists():
        metadata_path = target / "metadata.json"
        if metadata_path.is_file() and load_manifest(metadata_path).get("run_id") == row["run_id"]:
            return
        raise FileExistsError(f"Incomplete or conflicting trajectory needs inspection: {target}")
    target.mkdir(parents=True)
    copied = {}
    for key, filename in (("trace_path", "trace.json"), ("patch_path", "patch.patch"),
                          ("verifier_log_path", "verifier.log"), ("receipt_path", "receipt.json")):
        source = row.get(key)
        if source:
            shutil.copyfile(ROOT / source, target / filename)
            copied[key] = filename
    metadata = {"schema_version": 1, "run_id": row["run_id"], "task_id": row["task_id"],
                "experiment_id": row["experiment_id"], "outcome": row["pass_fail"],
                "category": category, "source": "official Kaggle Gemma 4 Developer Agent public development task",
                "license_and_use": "Competition data and Gemma terms apply; local analysis only, redistribution and training permission not established.",
                "holdout": False, "future_training_eligible": False,
                "agent_config_sha256": row["agent_config_sha256"],
                "model_runtime_profile": row["model_runtime_profile"],
                "tool_call_breakdown": row["tool_call_breakdown"],
                "files_modified": row["files_modified"],
                "verifier_counts": row["verifier_counts"], "verifier_exit_code": row["verifier_exit_code"],
                "copied_artifacts": copied,
                "artifact_sha256": {name: sha256(target / name) for name in copied.values()}}
    (target / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def ingest(run_dir: Path) -> dict:
    row = build_row(run_dir)
    allowed = {item["task_id"] for item in load_manifest(DEV)["tasks"]}
    if row["task_id"] not in allowed and not (row["experiment_id"] == "CAL-rich3894" and
                                                 row["task_id"] == "rich_3894" and
                                                 row["run_id"] in CALIBRATION):
        raise ValueError("Only frozen development tasks or known calibration runs may enter this ledger.")
    if any(old["run_id"] == row["run_id"] for old in existing_rows()):
        raise ValueError(f"Run already ingested: {row['run_id']}")
    preserve_trajectory(row)
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return row


def summarize(experiment_id: str) -> dict:
    rows = [row for row in existing_rows() if row["experiment_id"] == experiment_id]
    valid = [row for row in rows if row["evaluation_valid"]]
    tasks = {row["task_id"] for row in valid}
    solved = sum(row["pass_fail"] == "PASS" for row in valid)
    durations = [row["wall_clock_seconds"] for row in valid if row["wall_clock_seconds"] is not None]
    tokens = [row["completion_tokens"] for row in valid if row["completion_tokens"] is not None]
    return {"experiment_id": experiment_id, "runs": len(rows), "valid_runs": len(valid),
            "invalid_runs": len(rows) - len(valid), "tasks": len(tasks),
            "solved_runs": solved, "solve_rate": solved / len(valid) if valid else None,
            "median_task_seconds": statistics.median(durations) if durations else None,
            "median_completion_tokens": statistics.median(tokens) if tokens else None,
            "continuation_events": sum(row["continuation_events"] for row in valid),
            "failure_categories": dict(Counter(row["adjudicated_category"] or row["failure_category"]
                                               for row in valid if row["pass_fail"] == "FAIL")),
            "invalid_categories": dict(Counter(row["adjudicated_category"] or row["failure_category"]
                                               for row in rows if not row["evaluation_valid"]))}


def self_check() -> dict:
    known = [
        ("gguf-smoke-20260925T182020781393Z", 16384, 1, 9),
        ("gguf-output-cap-20260925T183540969763Z", 1708, 0, 14),
    ]
    for run_name, response_tokens, nudges, tool_events in known:
        trace = load_manifest(ROOT / "runs" / run_name / "smoke/traces/trace_rich_3894.json")
        facts = trace_facts(trace)
        if (facts["longest_response_tokens"] != response_tokens or
                facts["continuation_events"] != nudges or
                facts["actual_tool_events"] != tool_events):
            raise AssertionError(f"Trace extraction changed for {run_name}: {facts}")
    return {"historical_trace_extraction": "passed", "cases": len(known)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate-slice")
    commands.add_parser("self-check")
    ingest_parser = commands.add_parser("ingest")
    ingest_parser.add_argument("run_dir", type=Path)
    summary_parser = commands.add_parser("summarize")
    summary_parser.add_argument("experiment_id")
    args = parser.parse_args()
    if args.command == "validate-slice":
        result = validate_slice()
    elif args.command == "self-check":
        result = self_check()
    elif args.command == "ingest":
        result = ingest(args.run_dir)
    else:
        result = summarize(args.experiment_id)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
