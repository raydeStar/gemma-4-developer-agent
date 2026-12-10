"""Recompute weekend outcomes from permitted metadata; no task or patch inspection.

The butler counts the silver before accepting the celebratory arithmetic.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = {
    "c32_r1": ("eval/dev-loop/20261024-c32/evidence-r1/evidence/working/full54", "v2-c32"),
    "c32_r2": ("eval/dev-loop/20261024-c32/evidence-r2/evidence/working/full54", "v2-c32"),
    "c32_r3": ("eval/dev-loop/20261024-c32/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54", "v2-c32"),
    "c32_r4": ("eval/dev-loop/20261024-c32/kaggle-l4-swing16/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32/working/full54", "v2-c32"),
    "lean_r1": ("eval/dev-loop/20261025-c32lean/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-lean/working/full54", "v2-c32-lean"),
}
CONTROL = "ext-budgetaware-v2"
EXPOSED = {"marshmallow_1524"}
FIELDS = ("resolved", "status", "duration_seconds", "tool_calls", "test_exit_code", "exception", "skipped", "patch_chars")


def analyze():
    """Read only projected outcome metadata and preserve flagged rows separately."""
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "official/competition/experiment-split-v1.json").read_text(encoding="utf-8"))
    prohibited = set(policy["excluded_task_ids"])
    for name in ("confirmation", "singleton_sentinel"):
        prohibited.update(item["instance_id"] for item in split["splits"][name])
    out = {}
    for name, (base, candidate) in RUNS.items():
        rows = {}
        sources = []
        duplicates = []
        configured_scales = set()
        for path in sorted((ROOT / base / "groups").glob("*/summary.json")):
            raw = path.read_bytes()
            sources.append({"path": path.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(raw).hexdigest()})
            data = json.loads(raw)
            configured_scales.add(data.get("config", {}).get("time_scale"))
            for item in data.get("runs", []):
                trace_path = str(item.get("trace_path") or "").replace("\\", "/")
                match = re.search(r"/results/([^/]+)/traces/trace_(.+)\.json", trace_path)
                if not match or match.group(1) not in (CONTROL, candidate):
                    continue
                arm, task = match.groups()
                if task in prohibited:
                    raise RuntimeError(f"Excluded task metadata encountered: {task}")
                key = (task, arm)
                if key in rows:
                    duplicates.append(key)
                rows[key] = {field: item.get(field) for field in FIELDS}
                if name == "c32_r3":
                    trace_file = path.parent / "results" / arm / "traces" / f"trace_{task}.json"
                    trace_raw = trace_file.read_bytes()
                    trace = json.loads(trace_raw)
                    events = [step.get("extra", {}) for step in trace.get("steps", [])]
                    prompts = [event["elapsed_s"] for event in events if event.get("event_type") == "task_prompt" and isinstance(event.get("elapsed_s"), (int, float))]
                    times = [event["elapsed_s"] for event in events if isinstance(event.get("elapsed_s"), (int, float))]
                    if not prompts or not times:
                        raise RuntimeError(f"Missing trace timing metadata: {trace_file}")
                    rows[key]["trace_span_seconds"] = max(times) - min(prompts)
                    rows[key]["trace_last_event_type"] = events[-1].get("event_type")
                    sources.append({"path": trace_file.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(trace_raw).hexdigest(), "projection": "extra.event_type, extra.elapsed_s only"})
        tasks = sorted({task for task, arm in rows})
        missing = [(task, arm) for task in tasks for arm in (CONTROL, candidate) if (task, arm) not in rows]
        paired = [task for task in tasks if all((task, arm) in rows for arm in (CONTROL, candidate))]
        flagged = [{"task": task, "arm": arm, "test_exit_code": row["test_exit_code"], "status": row["status"], "exception": row["exception"], "skipped": row["skipped"]} for (task, arm), row in rows.items() if row["exception"] or row["skipped"] or row["test_exit_code"] in (2, 4)]
        flagged_tasks = {row["task"] for row in flagged}

        def view(task_ids):
            wins = [task for task in task_ids if rows[task, candidate]["resolved"] and not rows[task, CONTROL]["resolved"]]
            losses = [task for task in task_ids if rows[task, CONTROL]["resolved"] and not rows[task, candidate]["resolved"]]
            both = [task for task in task_ids if rows[task, CONTROL]["resolved"] and rows[task, candidate]["resolved"]]
            durations = {arm: sum(rows[task, arm]["duration_seconds"] or 0 for task in task_ids) for arm in (CONTROL, candidate)}
            joint_durations = {arm: sum(rows[task, arm]["duration_seconds"] or 0 for task in both) for arm in (CONTROL, candidate)}
            return {"n": len(task_ids), "repos": sorted({task.rsplit("_", 1)[0] for task in task_ids}), "control_solved": sum(bool(rows[task, CONTROL]["resolved"]) for task in task_ids), "candidate_solved": sum(bool(rows[task, candidate]["resolved"]) for task in task_ids), "wins": wins, "losses": losses, "ties": len(task_ids) - len(wins) - len(losses), "joint_solved": both, "net": len(wins) - len(losses), "total_duration_seconds": durations, "time_change_pct": 100 * (durations[candidate] / durations[CONTROL] - 1) if durations[CONTROL] else None, "joint_solved_time_ratio": joint_durations[candidate] / joint_durations[CONTROL] if joint_durations[CONTROL] else None, "wins_with_more_than_28_tool_calls": [task for task in wins if (rows[task, candidate]["tool_calls"] or 0) > 28], "wins_with_more_than_28_calls_and_control_at_28": [task for task in wins if (rows[task, candidate]["tool_calls"] or 0) > 28 and (rows[task, CONTROL]["tool_calls"] or 0) >= 28]}

        out[name] = {"candidate": candidate, "scheduled_returned_rows": len(rows), "distinct_tasks": len(tasks), "missing": missing, "duplicates": duplicates, "flagged": flagged, "all": view(paired), "sensitivity_excluding_flagged_and_exposure": view([task for task in paired if task not in flagged_tasks | EXPOSED]), "sources": sources, "tasks": tasks}
        if name == "c32_r3":
            if configured_scales != {0.85}:
                raise RuntimeError(f"Unexpected L4 full54 configured scales: {configured_scales}")

            def cap_projection(task_ids):
                projection = {}
                for arm in (CONTROL, candidate):
                    original = sum(rows[task, arm]["trace_span_seconds"] for task in task_ids)
                    last_types = {}
                    for task in task_ids:
                        last_type = rows[task, arm]["trace_last_event_type"]
                        last_types[last_type] = last_types.get(last_type, 0) + 1
                    arm_projection = {"n": len(task_ids), "solved": sum(bool(rows[task, arm]["resolved"]) for task in task_ids), "original_trace_span_seconds": original, "last_event_types": last_types, "cutoffs": {}}
                    for minutes in (8.0, 7.5, 7.0):
                        cutoff = minutes * 60 * 0.85
                        clipped = sum(min(rows[task, arm]["trace_span_seconds"], cutoff) for task in task_ids)
                        beyond = [task for task in task_ids if rows[task, arm]["trace_span_seconds"] > cutoff]
                        solved_beyond = [task for task in beyond if rows[task, arm]["resolved"]]
                        arm_projection["cutoffs"][str(minutes)] = {"effective_seconds": cutoff, "naive_clipped_sum_seconds": clipped, "reduction_from_recorded_seconds": original - clipped, "reduction_from_recorded_pct": 100 * (1 - clipped / original), "episodes_beyond_cutoff": len(beyond), "solved_episodes_beyond_cutoff": solved_beyond, "solved_episodes_at_or_before_cutoff": arm_projection["solved"] - len(solved_beyond)}
                    projection[arm] = arm_projection
                return projection

            out[name]["timecap_projection"] = {"configured_scale": 0.85, "reported_delivered_hosted_equivalent_scale": 0.687, "time_measure": "Max trace extra.elapsed_s minus first task_prompt extra.elapsed_s; excludes setup/verification duration in summary.duration_seconds; not proof of all termination/overrun time.", "warning": "Naive clipping of observed trace spans only. Not a scored counterfactual, patch-state proof, scheduler simulation, or hosted-wall bound. In-flight work and non-agent overhead may persist after cutoff.", "all": cap_projection(paired), "sensitivity_excluding_flagged_and_exposure": cap_projection([task for task in paired if task not in flagged_tasks | EXPOSED])}
    c32 = [out[key]["all"] for key in ("c32_r1", "c32_r2", "c32_r3", "c32_r4")]
    cumulative = {key: sum(run[key] for run in c32) for key in ("n", "control_solved", "candidate_solved", "ties", "net")}
    cumulative.update(wins=sum(len(run["wins"]) for run in c32), losses=sum(len(run["losses"]) for run in c32), distinct_tasks=len(set().union(*(set(out[key]["tasks"]) for key in ("c32_r1", "c32_r2", "c32_r3", "c32_r4")))), distinct_won_tasks=sorted(set().union(*(set(run["wins"]) for run in c32))), wins_with_more_than_28_tool_calls=sum(len(run["wins_with_more_than_28_tool_calls"]) for run in c32), wins_with_more_than_28_calls_and_control_at_28=sum(len(run["wins_with_more_than_28_calls_and_control_at_28"]) for run in c32), stable_win_all_four=sorted(set.intersection(*(set(run["wins"]) for run in c32))))
    cumulative["weighted_time_change_pct"] = 100 * (sum(run["total_duration_seconds"]["v2-c32"] for run in c32) / sum(run["total_duration_seconds"][CONTROL] for run in c32) - 1)
    out["c32_descriptive_aggregate"] = cumulative
    dest = Path(__file__).with_name("weekend-metadata-audit.json")
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    concise = {key: {field: value for field, value in run.items() if field not in ("sources", "tasks")} for key, run in out.items()}
    print(json.dumps(concise, indent=2))


if __name__ == "__main__":
    analyze()
