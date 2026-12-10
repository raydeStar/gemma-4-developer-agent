"""Metadata and own-tool-event audit of already consumed training runs, CPU only."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def obs(step):
    value = step.get("observation", {}).get("content", {})
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def summarize(rows):
    return {"runs": len(rows), "distinct_tasks": len({r['task'] for r in rows}),
            "repositories": len({r['repo'] for r in rows}),
            "outcomes": dict(Counter(r['outcome'] for r in rows))}


def main():
    eligibility_path = ROOT / "eval/execution-20261022/training-audit-eligibility.json"
    eligibility = load(eligibility_path)
    sources = eligibility["sources"]
    assert all(sha(ROOT / s["path"]) == s["sha256"] for s in sources), "Eligibility metadata changed"
    expansions = {p.resolve() for p in (ROOT / "eval/heldout-v2/source").glob("expansion-*/training-exclusions.json")}
    assert expansions <= {(ROOT / s["path"]).resolve() for s in sources}, "New exclusion ledger needs review"
    allowed = {r["task"]: r["repo"] for r in eligibility["eligible"]}
    assert not eligibility["excluded"] and len(allowed) == 202
    rows, missing, summaries = [], [], []
    for arm in ("a", "b"):
        base = ROOT / f"eval/lora-rft-20261020-v2gen/gen-{arm}/evidence/working/generation"
        summary_path = base / "summary.json"
        summary = load(summary_path)
        summaries.append({"path": str(summary_path.relative_to(ROOT)), "sha256": sha(summary_path),
                          "time_scale": summary["config"].get("time_scale"),
                          "group_parallel": summary["config"].get("group_parallel")})
        # Select outcome metadata only. Never inspect patches or verifier output fields.
        outcomes = {r["task"]: {k: r.get(k) for k in ("resolved", "status", "tool_calls", "patch_chars")}
                    for r in summary["runs"] if r["task"] in allowed and r["bundle"] == f"v2-{arm}"}
        for task, repo in sorted(allowed.items()):
            paths = list(base.glob(f"groups/*/results/v2-{arm}/traces/trace_{task}.json"))
            if len(paths) != 1 or task not in outcomes:
                missing.append({"task": task, "arm": arm, "paths": len(paths)})
                continue
            path = paths[0]
            trace = load(path)
            charged, first_mutation, first_check = 0, None, None
            ambiguous = 0
            missing_wrapper_status = 0
            shell_mutation_seen = False
            for step in trace.get("steps", []):
                calls = step.get("tool_calls", [])
                if not calls:
                    continue
                observation = obs(step)
                for call in calls:
                    name = call.get("function_name")
                    if name not in ("get_status", "submit_patch") and observation.get("status") in ("ok", "error") and observation.get("error_type") != "BudgetExceeded":
                        charged += 1
                    if observation.get("status") not in ("ok", "error"):
                        missing_wrapper_status += 1
                    if len(calls) != 1:
                        ambiguous += 1
                        continue
                    args = call.get("arguments", {})
                    if not isinstance(args, dict):
                        continue
                    event = {"step_id": step["step_id"], "charged_calls_proxy": charged,
                             "elapsed_s": step.get("observation", {}).get("extra", {}).get("elapsed_s",
                                                step.get("extra", {}).get("elapsed_s")),
                             "status": observation.get("status"), "error_type": observation.get("error_type"),
                             "tool": name}
                    if first_mutation is None and name in ("edit_file", "write_file") and observation.get("status") == "ok":
                        first_mutation = event
                    command = args.get("command", "") if name == "run_command" else ""
                    if not isinstance(command, str):
                        command = ""
                    if re.search(r"write_text\s*\(|write_bytes\s*\(|sed\s+-i|apply_patch", command):
                        shell_mutation_seen = True
                    # Lexical test-command signal only: not proof of test validity or a complete patch.
                    if first_mutation and not first_check and name == "run_command" and re.search(r"\b(?:pytest|unittest)\b", command):
                        first_check = event
            outcome = outcomes[task]
            label = ("resolved" if outcome["resolved"] else "unresolved") if outcome["status"] == "SUCCESS" else str(outcome["status"])
            rows.append({"task": task, "repo": repo, "arm": arm, "outcome": label,
                         "trace_path": str(path.relative_to(ROOT)), "trace_sha256": sha(path),
                         "first_successful_direct_mutation": first_mutation,
                         "first_later_named_test_command": first_check,
                         "shell_mutation_signal": shell_mutation_seen, "ambiguous_tool_events": ambiguous,
                         "observations_without_wrapper_status": missing_wrapper_status,
                         "charged_calls_proxy_final": charged, "recorded_tool_calls": outcome["tool_calls"],
                         "final_patch_nonempty": bool(outcome["patch_chars"])})
    subsets = {"all": rows,
               "any_direct_mutation": [r for r in rows if r["first_successful_direct_mutation"]],
               "no_direct_mutation": [r for r in rows if not r["first_successful_direct_mutation"]]}
    for name, key in [("direct_mutation", "first_successful_direct_mutation"),
                      ("later_named_test", "first_later_named_test_command")]:
        for cap in (16, 20, 24):
            subsets[f"{name}_by_call_{cap}"] = [r for r in rows if r[key] and r[key]["charged_calls_proxy"] <= cap]
        subsets[f"{name}_by_call_20_and_observed_360s"] = [r for r in rows if r[key]
            and r[key]["charged_calls_proxy"] <= 20 and isinstance(r[key]["elapsed_s"], (int, float))
            and r[key]["elapsed_s"] <= 360]
    result = {"scope": "Static census of 404 already-consumed training runs; no generation or replay",
              "eligibility_path": str(eligibility_path.relative_to(ROOT)), "eligibility_sha256": sha(eligibility_path),
              "eligibility_sources_current": True, "eligibility_sources": sources, "summary_sources": summaries,
              "missing": missing, "subsets": {k: summarize(v) for k, v in subsets.items()},
              "call_proxy_mismatches": sum(r["charged_calls_proxy_final"] != r["recorded_tool_calls"] for r in rows),
              "ambiguous_tool_events": sum(r["ambiguous_tool_events"] for r in rows),
              "observations_without_wrapper_status": sum(r["observations_without_wrapper_status"] for r in rows),
              "prior_audit": {"path": str((OUT / "headroom-audit.json").relative_to(ROOT)),
                              "sha256": sha(OUT / "headroom-audit.json"),
                              "correction": "Initial proxy counted pre-dispatch argument failures as charged tools. Now count recognized wrapper responses; retain unknown-status count and reconcile every final total."},
              "cautions": ["These training runs used time_scale=1.6 and six concurrent groups, not hosted timing.",
                           "Successful edit/write can affect temporary scripts/tests; it is not a review-ready source patch.",
                           "Named test command is a lexical signal, not evidence of semantic test quality or completeness.",
                           "Shell-based edits and arbitrary Python checks are not counted by the direct-mutation/check markers.",
                           "Tool headroom does not prove remaining wall time, restore fidelity, or benefit from intervention.",
                           "Eligibility is consumed-training only, not fresh validation. No cohort selected."],
              "rows": rows}
    with (OUT / "headroom-audit-v2.json").open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    print(json.dumps({k: result[k] for k in ["subsets", "missing", "call_proxy_mismatches", "ambiguous_tool_events"]}, indent=2))
    print("The butler has counted opportunities, not conjured victories.")


if __name__ == "__main__":
    main()
