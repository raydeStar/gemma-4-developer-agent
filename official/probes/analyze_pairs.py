"""Summarize the frozen paired development campaign without counting invalid history."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics

from bench_ledger import ROOT, existing_rows


PLAN = ROOT / "experiments/campaign-v2/plan.json"


def analyze() -> dict:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    scheduled = {entry["run_name"] for entry in plan["schedule"]}
    rows = [row for row in existing_rows() if row["run_id"] in scheduled]
    if len(rows) != plan["run_count"] or not all(row["evaluation_valid"] for row in rows):
        raise ValueError("Campaign must have all 20 valid qualified rows before pair analysis.")
    grouped = {}
    for row in rows:
        grouped.setdefault(row["task_id"], {})[row["arm"]] = row
    if len(grouped) != plan["task_count"] or any(set(arms) != {"neutral", "capped"} for arms in grouped.values()):
        raise ValueError("Every frozen task must have exactly one neutral and capped run.")
    pairs = []
    for task in [entry["task_id"] for entry in plan["schedule"][::2]]:
        arms = grouped[task]
        item = {"task_id": task}
        for arm in ("neutral", "capped"):
            row = arms[arm]
            item[arm] = {"result": row["pass_fail"], "task_seconds": row["wall_clock_seconds"],
                         "completion_tokens": row["completion_tokens"],
                         "longest_response_tokens": row["longest_response_tokens"],
                         "model_calls": row["model_calls"],
                         "tool_calls": row["budgeted_tool_calls"],
                         "continuation_events": row["continuation_events"],
                         "failure_category": row["adjudicated_category"] or row["failure_category"]}
        pairs.append(item)
    jointly_solved = [pair for pair in pairs if all(pair[arm]["result"] == "PASS" for arm in ("neutral", "capped"))]
    return {
        "schema_version": 1, "campaign_id": plan["campaign_id"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "task_count": len(pairs),
        "solved": {arm: sum(pair[arm]["result"] == "PASS" for pair in pairs)
                   for arm in ("neutral", "capped")},
        "jointly_solved": len(jointly_solved),
        "neutral_only_solved": [pair["task_id"] for pair in pairs if
                                pair["neutral"]["result"] == "PASS" and pair["capped"]["result"] != "PASS"],
        "capped_only_solved": [pair["task_id"] for pair in pairs if
                               pair["capped"]["result"] == "PASS" and pair["neutral"]["result"] != "PASS"],
        "jointly_solved_median_task_seconds": {arm: statistics.median(pair[arm]["task_seconds"]
            for pair in jointly_solved) if jointly_solved else None for arm in ("neutral", "capped")},
        "jointly_solved_median_completion_tokens": {arm: statistics.median(
            pair[arm]["completion_tokens"] for pair in jointly_solved) if jointly_solved else None
            for arm in ("neutral", "capped")},
        "continuation_events": {arm: sum(pair[arm]["continuation_events"] for pair in pairs)
                                for arm in ("neutral", "capped")},
        "capped_responses_at_limit": sum(pair["capped"]["longest_response_tokens"] >= 2048
                                         for pair in pairs),
        "pairs": pairs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(analyze(), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
