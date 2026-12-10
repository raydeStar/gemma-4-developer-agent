"""Reconcile the completed B00 audit without running tasks or changing history.

Inputs are a fixed list of audit/eligibility metadata and preserved trace hashes.
Historical commands are data. The butler checks the ledger; he does not summon it.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def adapt_term(term: dict) -> dict:
    """Rename historical H to requested M, retaining X/U and all source refs."""
    result = dict(term)
    result["historical_primary_provenance"] = term["primary_provenance"]
    result["primary_provenance"] = {"H": "M"}.get(
        term["primary_provenance"], term["primary_provenance"]
    )
    result["provenance_codes"] = [
        {"H": "M"}.get(code, code) for code in term["provenance_codes"]
    ]
    return result


def reconcile(workspace: Path) -> tuple[dict, dict, list[dict], list[dict]]:
    audit_dir = workspace / "experiments/b00-localization-audit"
    manifest = read_json(audit_dir / "manifest.json")
    inventory = read_json(audit_dir / "inventory.json")
    policy = read_json(workspace / "experiments/process-v1/policy.json")
    protected = read_json(workspace / "experiments/process-v1/protected-integrity.json")
    expected = {row["path"]: row["sha256"] for row in protected["files"]}
    baseline = read_json(workspace / "experiments/process-v1/candidate-status.json")["retained_baseline"]
    expected["runs/kaggle-neutral-package-20260926T115010522469Z/submission.zip"] = baseline["archive_sha256"]
    for rel in ("AGENTS.md", "PROMOTION_POLICY.md", "experiments/process-v1/policy.json",
                "experiments/process-v1/candidate-status.json", "experiments/process-v1/protected-integrity.json"):
        expected[rel] = sha256(workspace / rel)
    for row in manifest["authoritative_inputs"] + manifest["outputs"]:
        expected[row["path"]] = row["sha256"]
    expected[manifest["trajectory_inventory"]["path"]] = manifest["trajectory_inventory"]["sha256"]
    input_checks = []
    excluded = set(manifest["excluded_task_ids"]) | set(policy["excluded_task_ids"])
    for entry in inventory["entries"]:
        if entry["task_id"] in excluded:
            raise ValueError("Excluded task entered the preserved audit inventory")
        for prefix in ("trace", "metadata", "receipt", "run_manifest"):
            rel = entry[f"{prefix}_path"]
            expected_hash = entry[f"{prefix}_sha256"]
            input_checks.append({"path": rel, "expected_sha256": expected_hash})
            expected[rel] = expected_hash
    integrity = []
    for rel, expected_hash in sorted(expected.items()):
        path = (workspace / rel).resolve()
        if not path.is_relative_to(workspace):
            raise ValueError("Historical input escapes workspace")
        actual = sha256(path)
        integrity.append({"path": rel, "expected_sha256": expected_hash,
                          "actual_sha256": actual, "matches": actual == expected_hash})
    if any(not row["matches"] for row in integrity):
        raise ValueError("Preserved evidence drifted; do not reuse its conclusions")

    events = [json.loads(line) for line in (audit_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    with (audit_dir / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        summaries = list(csv.DictReader(stream))
    comparison = [event for event in events if event["stratum"].startswith("comparison_")]
    rows = [row for row in summaries if row["stratum"].startswith("comparison_")]
    if len(comparison) != manifest["observable_results"]["comparison_event_count"]:
        raise ValueError("Comparison event count disagrees with frozen manifest")
    counts = Counter(event["event_kind"] for event in comparison)
    term_counts = Counter()
    projections = []
    for event in comparison:
        if event["event_kind"] != "search":
            continue
        terms = [adapt_term(term) for term in event["query_terms"]]
        term_counts.update(term["primary_provenance"] for term in terms)
        projections.append({
            "run_id": event["run_id"], "task_id": event["task_id"],
            "qualified_outcome": event["qualified_outcome"],
            "source_events_jsonl_line": event["events_jsonl_line"],
            "trace_reference": event["trace_reference"],
            "step_id": event["step_id"], "query_or_path": event["query_or_path"],
            "query_terms": terms, "visible_paths": event["visible_paths"],
            "search_transition": event["search_transition"],
            "argument_integrity": event["argument_integrity"],
            "zero_result": event["zero_result"], "truncated": event["truncated"],
        })

    # This is a projection of existing records, never a fresh gold-label export.
    label_sources = {}
    for rel in ("experiments/e08-localization/score.json", "experiments/e10-localization/score-final.json"):
        scoring = read_json(workspace / rel)
        label_sources[rel] = sorted({row["instance_id"] for row in scoring["rows"]})
    tasks = sorted({row["task_id"] for row in rows})
    covered_tasks = sorted(set(tasks) & set().union(*(set(ids) for ids in label_sources.values())))
    checks = {
        "comparison_runs": len(rows), "comparison_unique_tasks": len(tasks),
        "comparison_events": len(comparison), "all_strata_events": len(events),
        "searches": counts["search"],
        "zero_result_searches": sum(event["zero_result"] for event in comparison if event["event_kind"] == "search"),
        "targeted_reads": counts["targeted_read"],
        "outcomes": dict(Counter(row["qualified_outcome"] for row in rows)),
        "strata": dict(Counter(row["stratum"] for row in summaries)),
        "event_kinds": dict(counts),
        "truncated_events": sum(bool(event["truncated"]) for event in comparison),
        "nonparsed_arguments": sum(event["argument_integrity"] != "PARSED" for event in comparison),
        "search_term_primary_provenance_counts": dict(term_counts),
    }
    if checks["searches"] != 62 or checks["targeted_reads"] != 88 or checks["zero_result_searches"] != 18:
        raise ValueError("Stored event counts disagree with the completed audit")
    if checks["outcomes"] != {"PASS": 7, "FAIL": 5} or len(tasks) != 9:
        raise ValueError("Stored comparison denominators disagree with the audit")
    if sha256(workspace / "CONFIDENCE_RUBRIC.md") != policy["confidence_rubric_sha256"]:
        raise ValueError("Frozen confidence rubric changed")

    per_run = []
    for row in rows:
        run_events = [event for event in comparison if event["run_id"] == row["run_id"]]
        per_run.append({
            **{key: row[key] for key in (
                "run_id", "task_id", "repository", "stratum", "qualified_outcome",
                "search_count", "targeted_read_count", "grounded_reformulation_count",
                "first_edit_step", "first_existing_agent_file_contact_step",
                "first_existing_agent_file_read_step", "first_existing_agent_file_edit_step",
                "first_reference_target_contact", "first_reference_target_read",
                "reference_hit_at_k", "reference_macro_recall_at_k", "reference_task_type",
            )},
            "listing_count": sum(event["event_kind"] == "tree_listing" for event in run_events),
            "truncated_events": sum(bool(event["truncated"]) for event in run_events),
            "nonparsed_arguments": sum(event["argument_integrity"] != "PARSED" for event in run_events),
        })
    receipt = {
        "schema_version": 1, "date": "2026-10-03", "mode": "reconcile completed audit; no re-extraction",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": manifest["decision"], "historical_audit_rubric": manifest["rubric"],
        "aggregate_checks": checks, "frozen_comparison_task_ids": tasks,
        "label_coverage": {"searched_permitted_scoring_sources": label_sources,
                           "matching_b00_tasks": covered_tasks,
                           "reference_contact_and_creation_metrics": "UNKNOWN"},
        "provenance_mapping": {"I": "issue", "T": "tree/path", "R": "observed repository evidence",
                               "M": "historical H: apparent ungrounded model hypothesis, not proof of hallucination",
                               "X": "retained separately: execution output", "U": "retained separately: ambiguous capture"},
        "historical_commands_executed": False, "fresh_tasks_opened": False,
        "raw_reference_or_test_patches_opened": False,
        "limits": manifest["limitations"],
    }
    preservation = {"schema_version": 1, "checked_at_utc": receipt["checked_at_utc"],
                    "frozen_inventory_hash_checks": len(input_checks),
                    "unique_protected_file_checks": len(integrity), "mismatches": 0,
                    "files": integrity}
    return preservation, receipt, per_run, projections


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    # Small synthetic checks protect the requested code mapping and uncertainty.
    for code in ("I", "T", "R", "X", "U", "H"):
        fixture = {"term": "synthetic", "primary_provenance": code,
                   "provenance_codes": [code], "source_event_refs": []}
        assert adapt_term(fixture)["primary_provenance"] == ("M" if code == "H" else code)
        assert fixture["primary_provenance"] == code
    preservation, receipt, rows, projections = reconcile(args.workspace.resolve())
    if args.output_dir is not None:
        output = args.output_dir.resolve()
        if not output.is_relative_to(args.workspace.resolve() / "experiments/restart-2026-10-03"):
            raise ValueError("Outputs must remain inside the dated restart folder")
        output.mkdir(parents=True, exist_ok=True)
        targets = [output / name for name in ("preservation.json", "audit-reconciliation.json",
                                              "per-run.csv", "query-provenance.jsonl")]
        if any(path.exists() for path in targets):
            raise FileExistsError("Evidence already exists; the ledger is not an erasable napkin")
        for path, value in zip(targets[:2], (preservation, receipt)):
            with path.open("x", encoding="utf-8") as stream:
                json.dump(value, stream, indent=2)
                stream.write("\n")
        with targets[2].open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        with targets[3].open("x", encoding="utf-8") as stream:
            for row in projections:
                stream.write(json.dumps(row, sort_keys=True) + "\n")
    print(json.dumps({"verdict": receipt["verdict"], "protected_files": preservation["unique_protected_file_checks"],
                      "mismatches": preservation["mismatches"], "aggregate_checks": receipt["aggregate_checks"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
