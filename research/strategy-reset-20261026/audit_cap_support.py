"""Project permitted trace metadata to challenge the cap proposal, without replay.

The butler checks the clock; he does not move its hands to improve the score.
"""
import collections
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIES = {
    "c32_full54_l4": ("eval/dev-loop/20261024-c32/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54", "v2-c32", .85),
    "lean_swing15_l4": ("eval/dev-loop/20261025-c32lean/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-lean/working/full54", "v2-c32-lean", .75),
}


def main():
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text())
    split = json.loads((ROOT / "official/competition/experiment-split-v1.json").read_text())
    excluded = set(policy["excluded_task_ids"])
    for kind in ("confirmation", "singleton_sentinel"):
        excluded.update(r["instance_id"] for r in split["splits"][kind])
    excluded.add("marshmallow_1524")
    result = {"at_utc": datetime.now(timezone.utc).isoformat(), "method": "Existing metadata only; no patch, prompt, stdout, stderr, or test content emitted. Durations estimated from trace/observation timestamps with explicit timeout substitution. Changed caps change initial budget information, so clipping is not a scored counterfactual.", "studies": {}}
    for study, (relative, candidate, scale) in STUDIES.items():
        grouped, flags, hashes = {}, set(), {}
        for summary in sorted((ROOT / relative / "groups").glob("*/summary.json")):
            raw = summary.read_bytes()
            hashes[summary.relative_to(ROOT).as_posix()] = hashlib.sha256(raw).hexdigest()
            for row in json.loads(raw)["runs"]:
                task, arm = row["task"], row["bundle"]
                if task in excluded:
                    continue
                if row.get("test_exit_code") in (2, 4) or row.get("exception") or row.get("skipped"):
                    flags.add(task)
                grouped[task, arm] = (row, summary.parent)
        tasks = sorted({task for task, _ in grouped} - flags)
        records = []
        for task in tasks:
            for arm in ("ext-budgetaware-v2", candidate):
                row, parent = grouped[task, arm]
                path = parent / "results" / arm / "traces" / f"trace_{task}.json"
                raw = path.read_bytes()
                hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(raw).hexdigest()
                trace = json.loads(raw)
                steps = trace["steps"]
                start = next(s["extra"]["elapsed_s"] for s in steps if s.get("extra", {}).get("event_type") == "task_prompt")
                times = [s["extra"]["elapsed_s"] - start for s in steps if isinstance(s.get("extra", {}).get("elapsed_s"), (int, float))]
                calls, denied, status_counts = [], [], collections.Counter()
                for step in steps:
                    for call in step.get("tool_calls", []):
                        name = call.get("function_name")
                        obs = step.get("observation", {})
                        if obs.get("extra", {}).get("tool_name") != name:
                            continue
                        try:
                            response = json.loads(obs.get("content", "{}"))
                        except (ValueError, TypeError):
                            response = {}
                        if not isinstance(response, dict):
                            response = {}
                        at = obs.get("extra", {}).get("elapsed_s", call.get("extra", {}).get("elapsed_s"))
                        if not isinstance(at, (int, float)):
                            continue
                        at -= start
                        times.append(at)
                        is_denied = "budgetexceeded" in str(response.get("error", "")).lower() or "budgetexceeded" in str(response.get("error_type", "")).lower() or "budgetexceeded" in str(obs.get("content", "")).lower()
                        if is_denied:
                            denied.append(at)
                        args = call.get("arguments", {})
                        filepath = str(args.get("filepath", args.get("path", ""))).replace("\\", "/")
                        basename = filepath.rsplit("/", 1)[-1]
                        source_like = bool(filepath) and not (filepath.startswith("/tmp/") or "/tests/" in "/" + filepath or basename.startswith("test_") or basename.endswith("_test.py") or basename in ("repro.py", "check.py", "conftest.py", "pyproject.toml", "setup.cfg", "tox.ini"))
                        success = response.get("status") in ("ok", "success") and not is_denied
                        status_counts[f"{name}:{response.get('status')}"] += 1
                        calls.append({"name": name, "at_s": at, "denied": is_denied, "successful_edit": success and name in ("edit_file", "write_file"), "source_like": source_like})
                timeout = re.search(r"Agent exceeded session timeout \(([0-9.]+) min\)", str(row.get("error_message", "")))
                has_final = any(s.get("extra", {}).get("event_type") == "final" for s in steps)
                end = max(times)
                if timeout:
                    end = max(end, float(timeout.group(1)) * 60)
                entry = {"task": task, "arm": arm, "resolved": row["resolved"], "estimated_agent_s": end, "explicit_timeout": bool(timeout), "has_final": has_final, "unresolved_endpoint": not timeout and not has_final, "post_denial_tail_s": max(0, end - min(denied)) if denied else 0, "denied_calls": len(denied), "tool_status_counts": dict(status_counts), "cutoffs": {}}
                for cap in (7.5, 7.0):
                    cutoff = cap * 60 * scale
                    late_edits = [c for c in calls if c["successful_edit"] and c["source_like"] and c["at_s"] > cutoff]
                    late_commands = [c for c in calls if c["name"] == "run_command" and not c["denied"] and c["at_s"] > cutoff]
                    entry["cutoffs"][str(cap)] = {"effective_s": cutoff, "clipped_seconds": max(0, end-cutoff), "ends_after": end > cutoff, "late_successful_source_like_edits": len(late_edits), "late_executed_command_responses": len(late_commands), "last_successful_source_like_edit_s": max((c["at_s"] for c in calls if c["successful_edit"] and c["source_like"]), default=None), "successful_edit_times": [round(c["at_s"], 3) for c in calls if c["successful_edit"] and c["source_like"]]}
                records.append(entry)
        summaries = {}
        for arm in ("ext-budgetaware-v2", candidate):
            subset = [r for r in records if r["arm"] == arm]
            seconds = sum(r["estimated_agent_s"] for r in subset)
            summaries[arm] = {"n": len(subset), "solved": sum(r["resolved"] for r in subset), "estimated_agent_seconds": seconds, "explicit_timeouts": sum(r["explicit_timeout"] for r in subset), "unknown_endpoints": sum(r["unresolved_endpoint"] for r in subset), "denied_calls": sum(r["denied_calls"] for r in subset), "post_denial_tail_seconds": sum(r["post_denial_tail_s"] for r in subset), "cutoffs": {}}
            for cap in ("7.5", "7.0"):
                solved_late = [r for r in subset if r["resolved"] and r["cutoffs"][cap]["ends_after"]]
                saved = sum(r["cutoffs"][cap]["clipped_seconds"] for r in subset)
                summaries[arm]["cutoffs"][cap] = {"clipped_seconds": saved, "estimated_saving_pct": 100*saved/seconds, "solved_end_after": [r["task"] for r in solved_late], "solved_with_late_source_edit": [r["task"] for r in solved_late if r["cutoffs"][cap]["late_successful_source_like_edits"]], "late_solved_details": [{"task": r["task"], **r["cutoffs"][cap]} for r in solved_late]}
        result["studies"][study] = {"scale": scale, "excluded_flagged_pairs": sorted(flags), "summaries": summaries, "records": records, "source_hashes": hashes}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = Path(__file__).with_name(f"cap-support-{stamp}.json")
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(dest), "studies": {k:v["summaries"] for k,v in result["studies"].items()}}, indent=2))


if __name__ == "__main__":
    main()
