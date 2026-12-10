"""Read preserved agent evidence; execute only the hand-authored toy controls below."""
from __future__ import annotations

import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "experiments/downstream-audit-2026-10-03"
RECENT = ROOT / "experiments/score-first-discovery-2026-10-03"
REFS = {}
sys.dont_write_bytecode = True


def reference(path, expected=None):
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f"Changed evidence: {path}")
    result = {"path": path.relative_to(ROOT).as_posix(), "sha256": digest}
    REFS[result["path"]] = result
    return result


def read_json(path, expected=None):
    ref = reference(path, expected)
    return json.loads((ROOT / ref["path"]).read_text(encoding="utf-8"))


def historical_scan(frozen, audit, helper):
    rows = []
    entries = {entry["run_id"]: entry for entry in frozen["inventory_entries"]}
    for run in audit["runs"]:
        if not run["stratum"].startswith("comparison_"):
            continue
        entry = entries[run["run_id"]]
        if entry["task_id"] in frozen["excluded_task_ids"]:
            raise ValueError("An excluded task cannot enter this scan")
        trace = read_json(entry["trace_path"], entry["trace_sha256"])
        events = {event["step_id"]: event for event in run["timeline"]
                  if event["stage"] in {"diagnostic", "python_execution_unqualified"}}
        hits = []
        script_versions = []
        for step in trace["steps"]:
            obs, integrity = helper.observation(step)
            event = events.get(step["step_id"])
            if event and event["exit_code"] == 0:
                lines = [line for line in obs.get("stdout", "").splitlines()
                         if re.match(r"^(?:Error|Failed|Test failed|Query test failed|Header test failed|Caught exception)\b", line)]
                if lines:
                    hits.append({"step_id": step["step_id"], "lines": lines,
                                 "observation_integrity": integrity,
                                 "truncated": event["truncated"],
                                 "trace_reference": event["trace_reference"]})
            for call in step.get("tool_calls", []):
                args = call.get("arguments")
                if (call.get("function_name") != "write_file" or not isinstance(args, dict)
                        or obs.get("status") != "ok" or not str(args.get("filepath", "")).endswith(".py")):
                    continue
                content = args.get("content")
                if not isinstance(content, str):
                    continue
                item = {"step_id": step["step_id"], "path": args["filepath"],
                        "content_sha256": hashlib.sha256(content.encode()).hexdigest()}
                try:
                    tree = ast.parse(content)
                    item["assert_nodes"] = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
                    item["exception_handlers"] = sum(isinstance(node, ast.ExceptHandler) for node in ast.walk(tree))
                    item["parsed"] = True
                except SyntaxError:
                    item["parsed"] = False
                script_versions.append(item)
        rows.append({"run_id": run["run_id"], "task_id": run["task_id"],
                     "stratum": run["stratum"], "qualified_outcome": run["qualified_outcome"],
                     "zero_exit_failure_text": hits, "successful_write_file_script_versions": script_versions,
                     "observed_formal_test_passes": run["observed_test_passes"],
                     "post_last_source_edit_diagnostics": run["post_last_source_edit_diagnostics"],
                     "uncertainty": run["uncertainty"]})
    return rows


def unicode_chain():
    folder = RECENT / "runs/time-1-1"
    audit = read_json(folder / "event-audit-r1.json")
    selected = []
    for event in audit["events"]:
        if event["sequence"] not in {4, 5, 19, 20}:
            continue
        response = read_json(event["response"]["path"], event["response"]["sha256"])
        call = response["choices"][0]["message"]["tool_calls"][0]
        args = json.loads(call["function"]["arguments"])
        result_ref = event["tool_calls"][0]["result"]["seen_in"]
        incoming = read_json(result_ref["path"], result_ref["sha256"])
        message = next(m for m in incoming["messages"] if m.get("tool_call_id") == call["id"])
        result = json.loads(message["content"])
        item = {"sequence": event["sequence"], "tool": call["function"]["name"],
                "response": event["response"], "result_source": result_ref,
                "call_id": call["id"], "result": result}
        if "content" in args:
            tree = ast.parse(args["content"])
            item["script_path"] = args["filepath"]
            item["script_sha256"] = hashlib.sha256(args["content"].encode()).hexdigest()
            item["literal_inputs"] = []
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "split_graphemes" and node.args
                        and isinstance(node.args[0], ast.Constant)):
                    value = ast.literal_eval(node.args[0])
                    item["literal_inputs"].append({
                        "source": ast.get_source_segment(args["content"], node.args[0]),
                        "codepoints": [f"U+{ord(char):04X}" for char in value],
                        "length": len(value)})
        else:
            item["command"] = args["command"]
        selected.append(item)
    assert selected[0]["literal_inputs"][0]["codepoints"] == ["U+FE0F"]
    assert selected[2]["literal_inputs"][0]["codepoints"] == ["U+005C", "U+0075", "U+0066", "U+0065", "U+0030", "U+0066"]
    assert selected[1]["result"].get("details", selected[1]["result"]).get("exit_code") == 124
    assert selected[3]["result"]["exit_code"] == 0
    return {"events": selected, "adjudication": reference(folder / "adjudication-r2.json"),
            "verifier": reference(folder / "verifier.json"),
            "finding": "The first VS16 input has one code point. The later script uses six literal backslash-u characters and exits zero. The original repro.py command is not replayed later in the captured trajectory.",
            "causal_limit": "The final patch was not executed in this research. Whether replaying the original input would reject it or improve repair is unmeasured."}


def synthetic_controls():
    # Exit zero is a process fact, not a knighthood for the patch.
    cases = [
        ("wrong_return_print_only", "def f(): return 1\nprint(f())\n", 0),
        ("wrong_return_caught_assertion", "def f(): return 1\ntry:\n assert f() == 2\nexcept AssertionError:\n print('Test failed')\n", 0),
        ("wrong_return_propagated_assertion", "def f(): return 1\nassert f() == 2\n", 1),
        ("correct_return_correct_expectation", "def f(): return 2\nassert f() == 2\n", 0),
        ("correct_return_wrong_expectation", "def f(): return 2\nassert f() == 3\n", 1),
        ("liveness_success_without_assert", "def f(): return None\nf()\n", 0),
        ("liveness_failure_bounded", "while True: pass\n", "TIMEOUT"),
    ]
    rows = []
    for name, source, expected in cases:
        started = time.perf_counter()
        try:
            result = subprocess.run([sys.executable, "-I", "-c", source], capture_output=True,
                                    text=True, timeout=0.75, cwd=HERE)
            observed = result.returncode
        except subprocess.TimeoutExpired:
            observed = "TIMEOUT"
        rows.append({"name": name, "source": source, "expected": expected, "observed": observed,
                     "elapsed_seconds": time.perf_counter() - started, "passed": observed == expected})
    if not all(row["passed"] for row in rows):
        raise RuntimeError("Synthetic semantics changed; inspect before relying on the report")
    return rows


def main():
    output = HERE / "evidence.json"
    if output.exists():
        raise FileExistsError("Preserve completed research; write a new revision instead")
    started = time.perf_counter()
    frozen = read_json(OLD / "frozen-inputs.json")
    current = read_json(RECENT / "frozen-inputs.json")
    for category in ["protected_files", "prior_artifacts", "sources"]:
        for ref in current[category]:
            reference(ref["path"], ref["sha256"])
    current_ledgers = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "experiments").rglob("ledger.jsonl"))
    frozen_ledgers = sorted(ref["path"] for ref in current["sources"] if ref["path"].endswith("/ledger.jsonl"))
    if current_ledgers != frozen_ledgers:
        raise ValueError("Reconcile new consumption ledgers before any trace read")
    audit = read_json(OLD / "audit-r2.json")
    helper_path = OLD / "audit.py"
    reference(helper_path)
    spec = importlib.util.spec_from_file_location("preserved_audit_helpers", helper_path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    rows = historical_scan(frozen, audit, helper)
    unicode = unicode_chain()
    recent = read_json(RECENT / "results-r1.json")
    for run_id in ["time-1-1", "time-1-2"]:
        reference(RECENT / "runs" / run_id / "event-audit-r1.json")
    controls = synthetic_controls()
    affected = [row for row in rows if row["zero_exit_failure_text"]]
    result = {
        "schema_version": 1, "kind": "research_evidence_not_promotion_gate_evidence",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "historical_comparison": {"runs": len(rows), "tasks": len({r["task_id"] for r in rows}),
                                  "outcomes": dict(Counter(r["qualified_outcome"] for r in rows)),
                                  "rows": rows},
        "zero_exit_failure_text_summary": {"commands": sum(len(r["zero_exit_failure_text"]) for r in affected),
                                            "runs": len(affected), "tasks": sorted({r["task_id"] for r in affected}),
                                            "all_affected_runs_passed": all(r["qualified_outcome"] == "PASS" for r in affected),
                                            "interpretation": "A lexical screen, not a failure diagnosis. Expected exceptions and legitimate fixture repairs require manual context."},
        "recent_comparison": {"runs": recent["real_task_runs"], "tasks": recent["distinct_real_tasks"],
                              "task_ids": ["rich_4006"], "outcomes": {"FAIL": 2},
                              "runtime": "Separate contemporaneous v28 budget comparison; do not pool as an unchanged historical control"},
        "unicode_input_drift": unicode,
        "synthetic_controls": controls,
        "synthetic_checks_passed": len(controls),
        "metadata_reconciliation": {"source_hashes_checked": len(current["sources"]),
                                    "protected_files_checked": len(current["protected_files"]),
                                    "prior_artifacts_checked": len(current["prior_artifacts"]),
                                    "ledger_set_unchanged": True, "fresh_validation_attestation": current["fresh_validation_attestation"]},
        "design_exposure": {"inspected_local_comparison_tasks": sorted({r["task_id"] for r in rows}),
                            "inherited_design_exposed_tasks": frozen["design_exposed_task_ids"],
                            "external_paper_example": ["django__django-13512"],
                            "external_exposure_scope": "Published SWE-Doctor narrative only; benchmark instance, gold patch and hidden tests not opened",
                            "fresh_local_tasks_opened": 0},
        "excluded_task_ids": frozen["excluded_task_ids"],
        "excluded_from_comparison": [{"run_id": r["run_id"], "task_id": r["task_id"], "stratum": r["stratum"]}
                                     for r in audit["runs"] if not r["stratum"].startswith("comparison_")],
        "limitations": ["Absence of an assert node does not invalidate liveness or explicit-exit checks.",
                        "write_file coverage excludes scripts created or modified by other tools.",
                        "Preserved truncation, malformed arguments and missing observations stay uncertain.",
                        "All four distinct failed historical tasks are Rich; this cannot establish cross-repository lift.",
                        "Synthetic controls establish Python semantics only; no measured target-model adherence or solve benefit."],
        "execution": {"inference_requests": 0, "services_started": 0, "docker_tasks_started": 0,
                      "historical_commands_executed": 0, "uploads": 0,
                      "collector_seconds": time.perf_counter() - started,
                      "whole_research_wall_time": None},
        "source_refs": sorted(REFS.values(), key=lambda r: r["path"]),
    }
    output.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "synthetic_passes": len(controls),
                      "zero_exit_summary": result["zero_exit_failure_text_summary"],
                      "seconds": result["execution"]["collector_seconds"],
                      "quip": "The thermometer has been checked; the patient has not been declared cured."}))


if __name__ == "__main__":
    main()
