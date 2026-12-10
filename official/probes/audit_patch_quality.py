"""Audit actual git patch paths without relying on unquoted diff-header regexes."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "experiments/ledger.jsonl"
PLAN = ROOT / "experiments/campaign-v2/plan.json"


def patch_entries(path: Path) -> list[dict]:
    result = subprocess.run(
        ["git", "apply", "--numstat", "-z", "--", str(path)],
        cwd=ROOT, capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"Could not parse {path}: {result.stderr.decode(errors='replace')}")
    entries = []
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        added, removed, raw_name = record.split(b"\t", 2)
        name = raw_name.decode("utf-8", errors="replace")
        entries.append({
            "path": name,
            "added": added.decode("ascii", errors="replace"),
            "removed": removed.decode("ascii", errors="replace"),
            "tool_text_in_path": any(marker in name for marker in
                                     ("<tool_call", "<|channel>", "SLR response", "\n")),
            "top_level_scratch_candidate": "/" not in name and
                (name.startswith(("test_", "reproduce_", "repro_", "scratch_", "tmp_")) or
                 name in ("repro.py", "reproduction.py")),
        })
    return entries


def report(plan_path: Path = PLAN) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    scheduled = {item["run_name"] for item in plan["schedule"]}
    rows = [json.loads(line) for line in LEDGER.read_text(encoding="utf-8").splitlines() if line]
    runs = []
    for row in rows:
        if row["run_id"] not in scheduled:
            continue
        patch = ROOT / row["patch_path"] if row.get("patch_path") else None
        entries = patch_entries(patch) if patch and patch.is_file() else []
        runs.append({
            "run_id": row["run_id"], "task_id": row["task_id"], "arm": row["arm"],
            "pass_fail": row["pass_fail"], "patch_present": bool(patch and patch.is_file()),
            "actual_file_count": len(entries), "ledger_file_count": len(row["files_modified"]),
            "actual_paths": entries,
            "repository_source_file_count": sum(item["path"].startswith(
                ("fastapi/", "rich/", "requests/", "httpx/")) for item in entries),
            "tool_text_path_count": sum(item["tool_text_in_path"] for item in entries),
            "scratch_candidate_count": sum(item["top_level_scratch_candidate"] for item in entries),
        })
    return {"schema_version": 1, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "campaign_id": plan["campaign_id"], "runs_audited": len(runs), "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = report(args.plan)
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized, encoding="utf-8")
    else:
        print(serialized, end="")


if __name__ == "__main__":
    main()
