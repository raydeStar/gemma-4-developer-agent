"""Static downstream event audit. Historical commands are never executable input."""
from __future__ import annotations

import csv
import argparse
import hashlib
import importlib.util
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOLS = {"run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"}
COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|skipped|errors?)\b", re.I)
TEST_RE = re.compile(r"\b(pytest|unittest|tox|nox|cargo\s+test|go\s+test|(?:npm|pnpm|yarn)\s+test)\b|\bpython(?:3)?\s+[^\s]*(?:test|repro)[^\s]*\.py\b", re.I)
PYTHON_RE = re.compile(r"\bpython(?:3)?\s+(?:-c\b|-(?:\s|$)|[^\s]+\.py\b)")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def observation(step):
    outer = step.get("observation")
    if outer is None:
        return {}, "MISSING"
    raw = outer.get("content", outer) if isinstance(outer, dict) else outer
    for _ in range(3):
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return {"content": raw}, "NON_JSON"
        if isinstance(raw, dict) and set(raw) == {"result"} and isinstance(raw["result"], str):
            raw = raw["result"]
            continue
        return (raw if isinstance(raw, dict) else {"content": raw}), "PARSED"
    return {"content": raw}, "AMBIGUOUS_WRAPPING"


def result_facts(obs, integrity):
    details = obs.get("details", {})
    if not isinstance(details, dict):
        details = {}
    text = "\n".join(str(obs.get(key, details.get(key, ""))) for key in ["stdout", "stderr", "content", "error_message", "error"])
    counts = {kind: sum(int(n) for n, k in COUNT_RE.findall(text) if k.lower().rstrip("s") == kind.rstrip("s"))
              for kind in ["passed", "failed", "skipped", "error"]}
    exit_code = obs.get("exit_code", details.get("exit_code"))
    if integrity == "MISSING":
        category = "MISSING_OBSERVATION"
    elif "collection" in text.lower() and (counts["error"] or "ImportError" in text or "ModuleNotFoundError" in text):
        category = "COLLECTION_OR_IMPORT_ERROR"
    elif obs.get("status") == "timeout" or obs.get("error_type") == "TimeoutExceeded" or exit_code == 124:
        category = "TIMEOUT"
    elif exit_code == 0 and counts["passed"] > 0 and not counts["failed"] and not counts["error"]:
        category = "OBSERVED_TEST_PASS"
    elif counts["failed"] or "AssertionError" in text:
        category = "OBSERVED_ASSERTION_OR_TEST_FAILURE"
    elif obs.get("status") == "error" or counts["error"] or (isinstance(exit_code, int) and exit_code != 0):
        category = "ERROR_OR_NONZERO_EXIT"
    elif exit_code == 0:
        category = "EXIT_ZERO_ONLY"
    else:
        category = "UNKNOWN"
    return {"status": obs.get("status", "UNKNOWN"), "exit_code": exit_code, "result_category": category,
            "test_counts": counts, "error_type": obs.get("error_type"),
            "budget_error": obs.get("error_type") == "BudgetExceeded" or "budget exceeded" in text.lower(),
            "unknown_tool_error": bool(re.search(r"Tool ['\"].+?['\"] not found", text)),
            "truncated": obs.get("is_truncated") is True}


def stage_kind(name, arguments, legacy):
    if name == "read_file" or legacy in {"search", "targeted_read", "tree_listing"}:
        return "inspection"
    if name in {"edit_file", "write_file"}:
        return "edit"
    if name == "submit_patch":
        return "submission"
    if name == "get_status":
        return "patch_inspection"
    command = arguments.get("command", "") if isinstance(arguments, dict) else ""
    if name == "run_command" and isinstance(command, str):
        if TEST_RE.search(command) or legacy == "test_execution":
            return "diagnostic"
        if PYTHON_RE.search(command):
            return "python_execution_unqualified"
        if re.search(r"\bgit\s+(?:diff|status)\b", command):
            return "patch_inspection"
    return "other_execution" if name == "run_command" else "unknown_tool"


def summarize(entry, trace, native, metadata, patch_audit=None, frozen_events=None):
    frozen_events = frozen_events or {}
    events = []
    for position, step in enumerate(trace.get("steps", [])):
        step_id = step.get("step_id", position + 1)
        calls = step.get("tool_calls") or []
        if not isinstance(calls, list):
            calls = []
        obs, integrity = observation(step)
        facts = result_facts(obs, integrity)
        for call_index, call in enumerate(calls):
            if not isinstance(call, dict):
                call = {}
            name = call.get("function_name", "UNKNOWN")
            arguments = call.get("arguments", {})
            argument_integrity = "PARSED" if isinstance(arguments, dict) else "MALFORMED"
            frozen = frozen_events.get((step_id, call_index), {})
            stage = stage_kind(name, arguments, frozen.get("event_kind"))
            path = arguments.get("filepath") if isinstance(arguments, dict) else None
            # Tool-text filenames can contain generated code. Preserve the flag,
            # hash and original reference; never copy the contaminated payload.
            safe_path = path if isinstance(path, str) and re.fullmatch(r"[A-Za-z0-9_./@+ -]+", path) else None
            event = {
                "run_id": entry["run_id"], "task_id": entry["task_id"], "step_id": step_id,
                "call_index": call_index, "tool_name": name, "stage": stage,
                "trace_reference": f"{entry['trace_path']}:step:{step_id}:call:{call_index}",
                "legacy_event_line": frozen.get("events_jsonl_line"),
                "argument_integrity": frozen.get("argument_integrity", argument_integrity),
                "observation_integrity": integrity, "observation_shared": len(calls) > 1,
                "target_path": safe_path, "target_path_hash": hashlib.sha256(str(path).encode()).hexdigest() if path is not None else None,
                "source_path_argument": isinstance(path, str) and path.startswith(entry["task_id"].split("_")[0] + "/"),
                "elapsed_seconds": call.get("extra", {}).get("elapsed_s", step.get("extra", {}).get("elapsed_s")),
                **facts,
            }
            if stage == "submission":
                event.update({"submitted_patch_bytes": obs.get("patch_size"), "submitted_file_count": obs.get("files_changed")})
            events.append(event)
    diagnostics = [event for event in events if event["stage"] == "diagnostic"]
    edits = [event for event in events if event["stage"] == "edit"]
    source_edits = [event for event in edits if event["source_path_argument"]]
    last_source_edit = max((event["step_id"] for event in source_edits), default=None)
    post_edit = [event for event in diagnostics if last_source_edit is not None and event["step_id"] > last_source_edit]
    submits = [event for event in events if event["stage"] == "submission"]
    successful_submits = [event for event in submits if event["status"] == "ok" and isinstance(event.get("submitted_patch_bytes"), int)
                          and event["submitted_patch_bytes"] > 0]
    patch_bytes = native.get("agent_patch_size")
    error = native.get("error")
    patch_lost = bool(successful_submits and patch_bytes == 0 and error)
    unknown = [event for event in events if event["tool_name"] not in TOOLS or event["unknown_tool_error"]]
    unknown_error = bool(re.search(r"Tool ['\"].+?['\"] not found", error or ""))
    source_count = patch_audit.get("repository_source_file_count") if patch_audit is not None else None
    scratch_only = (patch_audit is not None and patch_audit.get("patch_present") is True and source_count == 0
                    and patch_audit.get("scratch_candidate_count", 0) > 0)
    budget_terminal = bool(error and error.startswith(("Agent exceeded session timeout", "Agent exceeded turns budget", "Agent exceeded tool call budget")))
    compaction_steps = [step.get("step_id") for step in trace.get("steps", [])
                        if step.get("extra", {}).get("event_type") == "compaction"]
    traced_calls = sum(step.get("llm_call_count", 0) or 0 for step in trace.get("steps", []))
    root_calls = native.get("total_llm_calls")
    uncertainty = {
        "truncated_events": sum(event["truncated"] for event in events),
        "ambiguous_arguments": sum(event["argument_integrity"] != "PARSED" for event in events),
        "missing_observations": sum(event["observation_integrity"] == "MISSING" for event in events),
        "shared_observations": sum(event["observation_shared"] for event in events),
        "reference_location_labels": "UNKNOWN",
        "physical_usage_complete": "UNKNOWN: historical trace/root counters do not prove all physical or summary requests",
        "summary_calls": "UNKNOWN",
    }
    outcome = entry["qualified_outcome"]
    if entry["stratum"] == "invalid_infrastructure":
        primary = "INFRASTRUCTURE_ERROR"
    elif outcome == "PASS":
        primary = "RESOLVED"
    elif patch_lost:
        primary = "SUBMITTED_PATCH_LOST"
    elif unknown or unknown_error:
        primary = "UNKNOWN_TOOL_TERMINATION"
    elif scratch_only:
        primary = "SCRATCH_ONLY_NO_IMPLEMENTATION_PATCH"
    elif source_count is not None and source_count > 0:
        primary = "SOURCE_EDIT_BUT_UNRESOLVED_VERIFIER"
    else:
        primary = "UNRESOLVED_STAGE_UNKNOWN"
    terminal = {"run_id": entry["run_id"], "task_id": entry["task_id"], "stage": "terminal_outcome",
                "qualified_outcome": outcome, "native_resolved": native.get("resolved"),
                "verifier_exit_code": native.get("test_exit_code"), "error": error, "returned_patch_bytes": patch_bytes,
                "result_reference": f"{entry['receipt_path']}:wsl.result", "metadata_reference": entry["metadata_path"]}
    result = {
        "run_id": entry["run_id"], "task_id": entry["task_id"], "repository": entry["task_id"].split("_")[0],
        "stratum": entry["stratum"], "qualified_outcome": outcome, "primary_stage": primary,
        "native_result": native, "inspection_count": sum(event["stage"] == "inspection" for event in events),
        "edit_count": len(edits), "source_argument_edit_count": len(source_edits), "last_source_argument_edit_step": last_source_edit,
        "diagnostic_attempts": len(diagnostics), "diagnostic_categories": dict(Counter(event["result_category"] for event in diagnostics)),
        "observed_test_passes": sum(event["result_category"] == "OBSERVED_TEST_PASS" for event in diagnostics),
        "exit_zero_only_diagnostics": sum(event["result_category"] == "EXIT_ZERO_ONLY" for event in diagnostics),
        "post_last_source_edit_diagnostics": len(post_edit),
        "post_last_source_edit_test_passes": sum(event["result_category"] == "OBSERVED_TEST_PASS" for event in post_edit),
        "post_last_source_edit_diagnostic_refs": [event["trace_reference"] for event in post_edit],
        "python_execution_unqualified": sum(event["stage"] == "python_execution_unqualified" for event in events),
        "submission_count": len(submits), "successful_nonempty_submissions": len(successful_submits),
        "submission_refs": [event["trace_reference"] for event in submits],
        "last_successful_submit_bytes": successful_submits[-1]["submitted_patch_bytes"] if successful_submits else None,
        "returned_patch_bytes": patch_bytes, "patch_lost_after_submit": patch_lost,
        "unknown_tool_events": len(unknown), "unknown_tool_terminal": unknown_error,
        "budget_terminal": budget_terminal, "budget_error_tool_events": sum(event["budget_error"] for event in events),
        "root_call_limit_reached": isinstance(root_calls, int) and root_calls >= 40,
        "trace_llm_calls": traced_calls, "native_llm_calls": root_calls,
        "trace_native_counts_agree": root_calls == traced_calls,
        "visible_compaction_events": len(compaction_steps), "compaction_step_refs": compaction_steps,
        "source_files_in_patch": source_count, "scratch_only": scratch_only,
        "scratch_candidate_files": patch_audit.get("scratch_candidate_count") if patch_audit else None,
        "tool_text_filenames": patch_audit.get("tool_text_path_count") if patch_audit else None,
        "verifier_counts": metadata.get("verifier_counts", {}), "uncertainty": uncertainty,
        "timeline": events + [terminal],
    }
    return result


def aggregates(rows):
    comparison = [row for row in rows if row["stratum"].startswith("comparison_")]
    by_outcome = {}
    for outcome in ["PASS", "FAIL"]:
        group = [row for row in comparison if row["qualified_outcome"] == outcome]
        by_outcome[outcome] = {
            "runs": len(group), "distinct_tasks": len({row["task_id"] for row in group}),
            "repositories": sorted({row["repository"] for row in group}),
            "primary_stages": dict(Counter(row["primary_stage"] for row in group)),
            "budget_terminal_runs": sum(row["budget_terminal"] for row in group),
            "unknown_tool_runs": sum(bool(row["unknown_tool_events"] or row["unknown_tool_terminal"]) for row in group),
            "patch_lost_runs": sum(row["patch_lost_after_submit"] for row in group),
            "runs_without_observed_test_pass": sum(row["observed_test_passes"] == 0 for row in group),
            "root_call_limit_reached_runs": sum(row["root_call_limit_reached"] for row in group),
            "tool_text_filename_runs": sum(bool(row["tool_text_filenames"]) for row in group),
            "scratch_only_runs": sum(row["scratch_only"] for row in group),
        }
    return {"comparison_runs": len(comparison), "distinct_tasks": len({row["task_id"] for row in comparison}),
            "outcomes": by_outcome, "separate_strata": dict(Counter(row["stratum"] for row in rows if row not in comparison)),
            "comparison_tool_events": sum(len(row["timeline"]) - 1 for row in comparison),
            "diagnostic_attempts": sum(row["diagnostic_attempts"] for row in comparison),
            "truncated_events": sum(row["uncertainty"]["truncated_events"] for row in comparison),
            "ambiguous_arguments": sum(row["uncertainty"]["ambiguous_arguments"] for row in comparison)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", choices=["r2"], required=True)
    args = parser.parse_args()
    frozen = load(HERE / "frozen-inputs.json")
    for ref in frozen["source_refs"] + frozen["inventory_source_checks"]:
        assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
    events_by_run = defaultdict(dict)
    for line in (ROOT / "experiments/b00-localization-audit/events.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        events_by_run[event["run_id"]][(event["step_id"], event["call_index"])] = event
    patch_rows = {}
    for path in ["experiments/patch-audit-v2.json", "experiments/repeat-v3/patch-audit.json"]:
        for row in load(ROOT / path)["runs"]:
            if row["run_id"] in {entry["run_id"] for entry in frozen["inventory_entries"]}:
                patch_rows[row["run_id"]] = row
    rows = []
    for entry in frozen["inventory_entries"]:
        assert entry["task_id"] not in frozen["excluded_task_ids"]
        trace = load(ROOT / entry["trace_path"])
        metadata = load(ROOT / entry["metadata_path"])
        receipt = load(ROOT / entry["receipt_path"])
        native = receipt.get("wsl", {}).get("result", {})
        assert native.get("instance_id") == entry["task_id"]
        assert metadata["agent_config_sha256"] == "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765"
        rows.append(summarize(entry, trace, native, metadata, patch_rows.get(entry["run_id"]), events_by_run[entry["run_id"]]))
    summary = aggregates(rows)
    assert summary["comparison_runs"] == 12 and summary["distinct_tasks"] == 9
    assert summary["comparison_tool_events"] == 374
    assert summary["truncated_events"] == 30 and summary["ambiguous_arguments"] == 7
    receipt = {"schema_version": 1, "audited_at_utc": datetime.now(timezone.utc).isoformat(),
               "frozen_inputs_sha256": digest(HERE / "frozen-inputs.json"), "audit_script_sha256": digest(Path(__file__)),
               "summary": summary, "runs": rows, "inference_calls": 0, "historical_commands_executed": 0}
    receipt["correction_sha256"] = digest(HERE / "CORRECTION_R2.md")
    with (HERE / f"audit-{args.revision}.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    with (HERE / f"timeline-{args.revision}.jsonl").open("x", encoding="utf-8") as stream:
        for row in rows:
            for event in row["timeline"]:
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    columns = ["run_id", "task_id", "repository", "stratum", "qualified_outcome", "primary_stage",
               "diagnostic_attempts", "observed_test_passes", "exit_zero_only_diagnostics", "post_last_source_edit_diagnostics",
               "post_last_source_edit_test_passes", "successful_nonempty_submissions", "returned_patch_bytes", "budget_terminal",
               "root_call_limit_reached", "source_files_in_patch", "scratch_only", "tool_text_filenames", "unknown_tool_events",
               "patch_lost_after_submit", "visible_compaction_events"]
    with (HERE / f"failure-stage-matrix-{args.revision}.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, indent=2))
    for row in rows:
        print(json.dumps({key: row[key] for key in columns if key not in {"run_id"}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
