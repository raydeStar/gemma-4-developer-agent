"""Audit existing, eligible training traces without executing their commands.

Only agent tool events and outcome metadata are analyzed. Task prompts, reference
patches, verification tails and gold-control artifacts are never inspected.
The butler counts rejected requests; he does not grant them retrospectively.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "dev/lora"))
from heldout_exclusions import is_heldout  # noqa: E402
from extract_trajectories import reserved_tasks  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation(step):
    value = step.get("observation", {}).get("content", "")
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def classify_call(call):
    name = call.get("function_name", "")
    args = call.get("arguments", {})
    if not isinstance(args, dict):
        return "malformed", False
    required = {"edit_file": ("filepath", "old_string", "new_string"),
                "write_file": ("filepath", "content")}
    if name in required:
        valid = all(isinstance(args.get(k), str) for k in required[name])
        return ("mutation" if valid else "malformed_mutation"), valid
    if name == "run_command":
        command = args.get("command")
        if not isinstance(command, str) or not command.strip():
            return "malformed", False
        # This is a triage label, never permission to execute an arbitrary shell.
        mutation = re.search(r"write_text\s*\(|write_bytes\s*\(|\.write\s*\(|open\([^\n]*['\"](?:w|a)[b+]?['\"]|sed\s+-i|apply_patch|git\s+(?:apply|checkout|restore)|cat\s*[^\n]*>", command)
        if mutation:
            return "shell_mutation_unverified", True
        if re.search(r"pytest|unittest|py_compile|python[\d.]*\s+(?:-c|-\s|\S+\.py)", command):
            return "verification_or_python", True
        return "read_or_other_command", True
    if name == "submit_patch":
        return "submission", True
    if name in ("read_file", "get_status", "get_code_neighbors", "search_similar_code", "get_code_subgraph"):
        return "read", True
    return "other", False


def audit_trace(path, task, arm, outcome):
    trace = read_json(path)
    denied, mutations = [], []
    previous_elapsed = 0.0
    for step in trace.get("steps", []):
        if step.get("source") != "agent":
            continue
        elapsed = float(step.get("extra", {}).get("elapsed_s", previous_elapsed))
        obs = observation(step)
        for call in step.get("tool_calls", []):
            kind, shape_valid = classify_call(call)
            record = {
                "step_id": step["step_id"], "tool": call.get("function_name"),
                "category": kind, "shape_valid_only": shape_valid,
                "elapsed_s": elapsed,
                "generation_gap_upper_bound_s": max(0, elapsed - previous_elapsed),
                "observation_status": obs.get("status"),
                "error_type": obs.get("error_type"),
                "error_message": obs.get("error_message"),
                "arguments": call.get("arguments", {}),
            }
            if obs.get("error_type") == "BudgetExceeded":
                record["tool_budget_denial"] = "tool call budget" in str(obs.get("error_message", "")).lower()
                denied.append(record)
            elif kind in ("mutation", "shell_mutation_unverified") and obs.get("status") == "ok":
                mutations.append({k: record[k] for k in ("step_id", "tool", "category", "elapsed_s")})
        previous_elapsed = max(previous_elapsed, elapsed)
    first = next((r for r in denied if r["tool_budget_denial"] and r["category"] in ("mutation", "shell_mutation_unverified")), None)
    return {
        "task": task, "arm": arm, "resolved": outcome.get("resolved"),
        "wall_seconds": outcome.get("wall_seconds"),
        "test_exit_code": outcome.get("test_exit_code"),
        "has_exception": bool(outcome.get("exception")),
        "skipped": bool(outcome.get("skipped")),
        "trace_path": str(path.relative_to(ROOT)), "trace_sha256": digest(path),
        "denied": denied, "first_denied_mutation": first,
        "successful_mutations_before_denial": mutations,
    }


def main():
    roster_path = ROOT / "eval/dev-loop/20261014-morning/lora-inputs/manifest.json"
    pool_path = ROOT / "eval/lora-rft-20261016/dataset-v2/pool__pool-manifest.json"
    pool = read_json(pool_path)
    assert digest(roster_path) == pool["source_manifest_sha256"], "Pool roster identity changed"
    roster = {r["instance_id"]: r for r in read_json(roster_path)["roster"]}
    policy_path = ROOT / "experiments/process-v1/policy.json"
    audit_manifest = ROOT / "experiments/b00-localization-audit/manifest.json"
    forbidden = set(read_json(policy_path)["excluded_task_ids"])
    forbidden.update(read_json(audit_manifest)["excluded_task_ids"])
    forbidden.update(reserved_tasks())
    consumption = ROOT / "eval/onpolicy-20261013/prepared-2150/training-consumption.json"
    consumed = set(read_json(consumption)["instance_ids"])
    eligible, excluded = [], []
    for task in pool["task_ids"]:
        row = roster[task]
        reasons = []
        if task in forbidden:
            reasons.append("policy_or_reserved_split")
        if is_heldout(row):
            reasons.append("reserved_transfer_metadata")
        if task not in consumed:
            reasons.append("not_in_training_consumption")
        (excluded if reasons else eligible).append({"task": task, "repo": row["repo"], "reasons": reasons})
    ledgers = [roster_path, pool_path, policy_path, audit_manifest, consumption,
               ROOT / "official/competition/experiment-split-v1.json",
               ROOT / "eval/heldout/training-exclusions.json",
               ROOT / "eval/heldout-v2/training-exclusions.json",
               ROOT / "eval/heldout-v2/source/repository-alias-exclusions-20261012.json"]
    ledgers.extend((ROOT / "eval/heldout-v2/source").glob("expansion-*/training-exclusions.json"))
    eligibility = {"eligible": eligible, "excluded": excluded,
                   "sources": [{"path": str(p.relative_to(ROOT)), "sha256": digest(p)} for p in ledgers]}
    (OUT / "training-audit-eligibility.json").write_text(json.dumps(eligibility, indent=2), encoding="utf-8")
    rows, missing, summary_sources = [], [], []
    eligible_ids = {r["task"] for r in eligible}
    for run in ("a", "b"):
        root = ROOT / f"eval/lora-rft-20261020-v2gen/gen-{run}/evidence/working/generation"
        summary_path = root / "summary.json"
        summary = read_json(summary_path)
        summary_sources.append({"path": str(summary_path.relative_to(ROOT)), "sha256": digest(summary_path),
                                "time_scale": summary["config"].get("time_scale"),
                                "group_parallel": summary["config"].get("group_parallel")})
        outcomes = {(r["task"], r["bundle"]): r for r in summary["runs"]}
        for task in sorted(eligible_ids):
            paths = list(root.glob(f"groups/*/results/v2-{run}/traces/trace_{task}.json"))
            if len(paths) != 1:
                missing.append({"task": task, "arm": run, "paths": len(paths)})
                continue
            result = audit_trace(paths[0], task, run, outcomes[task, f"v2-{run}"])
            result["repo"] = roster[task]["repo"]
            rows.append(result)
    (OUT / "rejected-edit-details.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    events = [d for r in rows for d in r["denied"]]
    cases = [r for r in rows if r["first_denied_mutation"]]
    summary = {
        "scope": "Existing v2 generation traces on eligible, already exposed public training tasks; no inference or replay",
        "eligible_tasks": len(eligible), "excluded_tasks": excluded,
        "tasks_audited": len({r["task"] for r in rows}), "task_runs_audited": len(rows),
        "repositories": len({r["repo"] for r in rows}), "missing": missing,
        "summary_sources": summary_sources,
        "denied_events": len(events), "denied_categories": dict(collections.Counter(e["category"] for e in events)),
        "runs_with_denials": sum(bool(r["denied"]) for r in rows),
        "first_denied_mutation_runs": len(cases),
        "first_denied_mutation_distinct_tasks": len({r["task"] for r in cases}),
        "first_denied_mutation_repositories": len({r["repo"] for r in cases}),
        "first_denied_mutation_outcomes": dict(collections.Counter("resolved" if r["resolved"] else "unresolved" for r in cases)),
        "cases": [{"task": r["task"], "arm": r["arm"], "repo": r["repo"], "resolved": r["resolved"],
                   "step": r["first_denied_mutation"]["step_id"], "tool": r["first_denied_mutation"]["tool"],
                   "elapsed_s": round(r["first_denied_mutation"]["elapsed_s"], 2),
                   "category": r["first_denied_mutation"]["category"]} for r in cases],
    }
    (OUT / "rejected-edit-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
