"""CPU-only descriptive readout of the frozen v9 study; never starts or retries work."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
PREP = Path(__file__).resolve().parent / "exact-engine-preparation"
sys.path.insert(0, str(ROOT / "dev/loop"))
import retry_waste


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def outcome(row):
    if row is None:
        return "MISSING"
    if row.get("skipped"):
        return "SKIPPED"
    if row.get("exception"):
        return "ERROR"
    error = str(row.get("error_message") or "")
    if error:
        if row.get("resolved") is True:
            return "UNVERIFIED"
        if "Agent exceeded session timeout" in error:
            return "FAIL_TIMEOUT"
        if "Agent exceeded tool call budget" in error or "Agent exceeded turn" in error:
            return "FAIL_BUDGET"
        return "ERROR"
    if row.get("resolved") is True:
        return "PASS" if row.get("test_exit_code") == 0 else "UNVERIFIED"
    if row.get("resolved") is False:
        if row.get("status") == "ERROR" or row.get("test_exit_code", 0) in (-1, None):
            return "UNVERIFIED"
        return "FAIL"
    return "UNVERIFIED"


def schedule(summary, tasks, bundles):
    expected = {(b, t) for b in bundles for t in tasks}
    found = {}
    for row in summary.get("runs", []):
        key = (row.get("bundle"), row.get("task"))
        if key not in expected:
            raise ValueError(f"Unexpected row {key}; no traces opened")
        if key in found:
            raise ValueError(f"Duplicate row {key}; no silent overwriting")
        found[key] = row
    return [(b, t, found.get((b, t))) for t in tasks for b in bundles]


def generation_usage(trace, summary_calls):
    lengths, ambiguous, no_usage, cross_event = [], [], [], []
    observed_completion = 0
    for index, step in enumerate(trace.get("steps", [])):
        metrics = step.get("metrics") or {}
        value = metrics.get("completion_tokens")
        calls = step.get("llm_call_count")
        if not metrics:
            if step.get("source") == "agent":
                no_usage.append(index)
            continue
        if number(value) and value >= 0:
            observed_completion += value
        if number(value) and value >= 0 and calls == 1:
            lengths.append(value)
            timestamp = (step.get("extra") or {}).get("timestamp")
            if any((tool.get("extra") or {}).get("usage") and
                   (tool.get("extra") or {}).get("timestamp") != timestamp
                   for tool in step.get("tool_calls", [])):
                cross_event.append(index)
        else:
            ambiguous.append(index)
    final = (trace.get("final_metrics") or {}).get("total_completion_tokens")
    reconciled = number(final) and final == observed_completion
    coverage = (isinstance(summary_calls, int) and summary_calls > 0
                and len(lengths) == summary_calls and not ambiguous and not cross_event and reconciled)
    return {"usage_records": len(lengths), "metric_records_ge_2000": sum(n >= 2000 for n in lengths),
            "max_completion_tokens": max(lengths) if lengths else None,
            "observed_completion_tokens": observed_completion, "final_completion_tokens": final,
            "summary_llm_calls": summary_calls, "ambiguous_metric_steps": ambiguous,
            "agent_steps_without_usage": no_usage, "cross_event_merged_steps": cross_event,
            "final_total_reconciles": reconciled, "usage_record_count_consistent_with_calls": coverage}


def trace_metrics(trace, summary_calls):
    metrics, calls = retry_waste.analyze(trace)
    first = next((c for c in calls if c["tool"] in ("write_file", "edit_file") and c["kind"] == "ok"), None)
    start = next(((s.get("extra") or {}).get("timestamp") for s in trace.get("steps", [])
                  if number((s.get("extra") or {}).get("timestamp"))), None)
    first_seconds = None
    if first is not None:
        step = trace["steps"][first["step"]]
        tool = next((t for t in step.get("tool_calls", []) if t.get("tool_call_id") == first["tool_call_id"]), {})
        when = (tool.get("extra") or {}).get("timestamp")
        if number(start) and number(when) and when >= start:
            first_seconds = when - start
    kinds = Counter(c["kind"] for c in calls)
    rejected = sum(kinds[k] for k in ("missing_parameter", "tool_error"))
    return {"calls": len(calls), "observation_kinds": dict(kinds), "rejected_calls": rejected,
            "rejected_edits": sum(c["tool"] in ("write_file", "edit_file") and c["kind"] in ("missing_parameter", "tool_error") for c in calls),
            "identical_consecutive_repeat_calls": sum(a["identity"] == b["identity"] for a, b in zip(calls, calls[1:])),
            "has_failing_spiral": metrics["has_spiral"], "failing_spiral_calls": metrics["spiral_failed_calls"],
            "wasted_retry_calls": metrics["wasted_retry_calls"],
            "first_successful_edit_call": first["index"] + 1 if first is not None else None,
            "first_successful_edit_seconds": first_seconds,
            "generation_usage": generation_usage(trace, summary_calls)}


def distribution(values):
    values = [v for v in values if number(v)]
    return {"observations": len(values), "sum": sum(values), "mean": statistics.mean(values) if values else None,
            "median": statistics.median(values) if values else None, "maximum": max(values) if values else None}


def aggregate(rows):
    traces = [r["trace_metrics"] for r in rows if r.get("trace_metrics")]
    usage = [t["generation_usage"] for t in traces]
    calls = sum(t["calls"] for t in traces)
    rejected = sum(t["rejected_calls"] for t in traces)
    long_n = sum(u["metric_records_ge_2000"] for u in usage)
    usage_n = sum(u["usage_records"] for u in usage)
    return {"scheduled": len(rows), "outcomes": dict(Counter(r["outcome"] for r in rows)),
            "raw_resolved_true": sum(r.get("resolved") is True for r in rows),
            "trace_coverage": len(traces), "observed_tool_calls": calls,
            "rejected_calls": rejected, "rejected_calls_per_100": rejected * 100 / calls if calls else None,
            "rejected_edits": sum(t["rejected_edits"] for t in traces),
            "observation_kinds": dict(sum((Counter(t["observation_kinds"]) for t in traces), Counter())),
            "identical_consecutive_repeat_calls": sum(t["identical_consecutive_repeat_calls"] for t in traces),
            "runs_with_failing_spiral": sum(t["has_failing_spiral"] for t in traces),
            "failing_spiral_calls": sum(t["failing_spiral_calls"] for t in traces),
            "wasted_retry_calls": sum(t["wasted_retry_calls"] for t in traces),
            "first_successful_edit_call": distribution(t["first_successful_edit_call"] for t in traces),
            "first_successful_edit_seconds": distribution(t["first_successful_edit_seconds"] for t in traces),
            "wall_seconds": distribution(r.get("wall_seconds") for r in rows),
            "duration_seconds": distribution(r.get("duration_seconds") for r in rows),
            "usage": {"runs_with_usage_count_consistent_with_calls": sum(u["usage_record_count_consistent_with_calls"] for u in usage),
                      "usage_records": usage_n, "metric_records_ge_2000": long_n,
                      "long_percent_of_usage_records": long_n * 100 / usage_n if usage_n else None,
                      "observed_completion_tokens": sum(u["observed_completion_tokens"] for u in usage),
                      "max_completion_tokens": max((u["max_completion_tokens"] for u in usage if u["max_completion_tokens"] is not None), default=None)}}


def paired(rows, tasks, bundles):
    lookup = {(r["bundle"], r["task"]): r for r in rows}
    valid = {"PASS", "FAIL", "FAIL_TIMEOUT", "FAIL_BUDGET"}
    result = {k: [] for k in ("wins", "losses", "both_pass", "both_fail", "ineligible")}
    for task in tasks:
        a, b = (lookup[(bundle, task)] for bundle in bundles)
        if a["outcome"] not in valid or b["outcome"] not in valid:
            result["ineligible"].append(task)
        elif b["outcome"] == "PASS" and a["outcome"] != "PASS":
            result["wins"].append(task)
        elif a["outcome"] == "PASS" and b["outcome"] != "PASS":
            result["losses"].append(task)
        else:
            result["both_pass" if a["outcome"] == "PASS" else "both_fail"].append(task)
    return result


def readout(directory):
    plan_path = PREP / "lora-v9-plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    tasks, bundles = plan["config"]["tasks"], plan["config"]["bundles"]
    if set(tasks) & retry_waste.blocked_ids():
        raise ValueError("Frozen cohort now intersects exclusions; no result content opened")
    summary_path = directory / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    records = schedule(summary, tasks, bundles)
    admission_path = directory / "runtime-admission.json"
    admission = json.loads(admission_path.read_text(encoding="utf-8")) if admission_path.exists() else {}
    expected_admission = json.loads((PREP / "dataset/launch-admission.json").read_text(encoding="utf-8"))
    checks = {"config_exact": summary.get("config") == plan["config"],
              "runtime_plan_hash": admission.get("frozen_plan_sha256") == sha(plan_path),
              "runtime_code_map": admission.get("code_member_sha256") == plan["code_member_sha256"],
              "runtime_files": admission.get("files") == expected_admission["runtime_file_sha256"],
              "runtime_packages": admission.get("packages") == expected_admission["package_versions"],
              "summary_packages": all(admission.get("packages", {}).get(k) == v for k, v in summary.get("env", {}).get("package_versions", {}).items()) and bool(summary.get("env", {}).get("package_versions")),
              "adapter_hashes": summary.get("adapter_input_sha256") == plan["config"]["adapter_sha256"],
              "finished_marker": number(summary.get("finished")),
              "all_scheduled_rows_returned": all(r is not None for _, _, r in records)}
    rows = []
    for bundle, task, row in records:
        item = {"bundle": bundle, "task": task, "repo": task.split("_")[0], "outcome": outcome(row)}
        if row is not None:
            for key in ("resolved", "status", "duration_seconds", "wall_seconds", "total_llm_calls", "tool_calls", "test_exit_code", "error_message", "exception", "skipped", "patch_chars"):
                if key in row:
                    item[key] = row[key]
            path = directory / "results" / bundle / "traces" / f"trace_{task}.json"
            if path.exists():
                item["trace"] = {"path": str(path.resolve()), "sha256": sha(path)}
                item["trace_metrics"] = trace_metrics(json.loads(path.read_text(encoding="utf-8")), row.get("total_llm_calls"))
        rows.append(item)
    by_repo = {repo: {"arms": {b: aggregate([r for r in rows if r["bundle"] == b and r["repo"] == repo]) for b in bundles},
                      "paired": paired(rows, [t for t in tasks if t.split("_")[0] == repo], bundles)}
               for repo in sorted({t.split("_")[0] for t in tasks})}
    return {"study": plan["study"], "scope": plan["context"], "integrity_checks": checks,
            "integrity_verified": all(checks.values()), "plan_sha256": sha(plan_path),
            "summary": {"path": str(summary_path.resolve()), "sha256": sha(summary_path)},
            "runtime_admission_sha256": sha(admission_path) if admission_path.exists() else None,
            "readout_script_sha256": sha(Path(__file__)),
            "metric_script_sha256": sha(ROOT / "dev/loop/retry_waste.py"),
            "arms": {b: aggregate([r for r in rows if r["bundle"] == b]) for b in bundles},
            "paired": paired(rows, tasks, bundles), "by_repo": by_repo, "rows": rows,
            "shared_vllm_window_not_attributed_to_arms": summary.get("vllm_window"),
            "caveats": ["Descriptive development comparison on 32 exposed tasks in two repositories; no promotion or upload authorization.",
                        "A100 proxy with six request slots and time_scale1.3, not hosted four-L4 hardware; verifier240s versus reported hosted300s.",
                        "Missing, skipped, error and unverified rows remain in the scheduled denominator and are excluded from valid paired outcomes.",
                        "Length rates describe metric-bearing ATIF records, a per-generation proxy only when usage-record count matches reported model calls, final totals reconcile, and no cross-event tool-usage merge is detected. ATIF llm_call_count defaults to1 and does not independently prove one generation; agent steps without usage are reported separately.",
                        "Summary total_tokens is not used: prior artifacts contain zero despite nonzero trace usage. Shared vLLM counters cannot identify arm tokens.",
                        "First successful edit means a write/edit observation classified as ok, not proof that the resulting patch is correct.",
                        "Failing spiral means at least three identical consecutive failing calls; wasted retries are length minus one, unlike the historical heldout_compare metric."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = readout(args.directory)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"integrity_checks": report["integrity_checks"], "arms": report["arms"], "paired": report["paired"]}, indent=2))
    print("The ledger includes the missing seats, not merely the guests who arrived.")


if __name__ == "__main__":
    main()
