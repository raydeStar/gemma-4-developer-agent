"""Freeze permitted metadata identities; never use the historical task loader."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DENIED = ("fastapi_14482", "quarantine", "reference_patch", "test_patch", "holdout")


def digest(path):
    lowered = path.relative_to(ROOT).as_posix().lower()
    if any(word in lowered for word in DENIED) or lowered.startswith("official/competition/"):
        raise ValueError(f"Protected material is not an audit input: {lowered}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    policy = load(ROOT / "experiments/process-v1/policy.json")
    prior = load(ROOT / "experiments/b00-localization-audit/manifest.json")
    inventory = load(ROOT / "experiments/b00-localization-audit/inventory.json")
    excluded = set(policy["excluded_task_ids"]) | set(prior["excluded_task_ids"])
    checks = []
    for entry in inventory["entries"]:
        assert entry["task_id"] not in excluded
        for key in ["trace", "metadata", "receipt", "run_manifest"]:
            path = ROOT / entry[f"{key}_path"]
            actual = digest(path)
            assert actual == entry[f"{key}_sha256"], str(path)
            checks.append({"path": path.relative_to(ROOT).as_posix(), "sha256": actual,
                           "run_id": entry["run_id"]})
    ledger_paths = sorted((ROOT / "experiments").rglob("ledger.jsonl"))
    assert set(path.relative_to(ROOT).as_posix() for path in ledger_paths) == {
        "experiments/ledger.jsonl", "experiments/quick-v1/ledger.jsonl"}
    consumed = set()
    ledger_summaries = []
    selected_ids = {entry["run_id"] for entry in inventory["entries"]}
    selected_ledger = []
    for path in ledger_paths:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        consumed.update(row["task_id"] for row in rows)
        ledger_summaries.append({"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path),
                                 "row_count": len(rows), "consumed_task_ids": sorted({row["task_id"] for row in rows})})
        for row in rows:
            if row["run_id"] in selected_ids:
                selected_ledger.append({key: row.get(key) for key in [
                    "run_id", "task_id", "pass_fail", "task_error", "infrastructure_error",
                    "patch_bytes", "patch_generated", "files_modified", "model_calls", "model_calls_from_trace",
                    "completion_tokens", "budgeted_tool_calls", "longest_response_tokens", "recovery_event_types"]})
    assert all(entry["task_id"] in consumed for entry in inventory["entries"])
    inputs = ["AGENTS.md", "PROMOTION_POLICY.md", "CONFIDENCE_RUBRIC.md",
              "experiments/process-v1/policy.json", "experiments/process-v1/candidate-status.json",
              "experiments/b00-localization-audit/inventory.json", "experiments/b00-localization-audit/manifest.json",
              "experiments/b00-localization-audit/events.jsonl", "experiments/b00-localization-audit/extractor.py",
              "experiments/ledger.jsonl", "experiments/adjudications.jsonl", "experiments/quick-v1/ledger.jsonl",
              "experiments/patch-audit-v2.json", "experiments/repeat-v3/patch-audit.json",
              "AGENTTOOL_CPU_REPORT_2026-09-26.md", "experiments/runtime-contract-2026-10-03/analysis.json",
              "experiments/runtime-contract-2026-10-03/manifest.json", "official/probes/promotion_gate.py"]
    protected = []
    for row in load(ROOT / "experiments/restart-2026-10-03/preservation.json")["files"]:
        actual = digest(ROOT / row["path"])
        assert actual == row["actual_sha256"]
        protected.append({"path": row["path"], "sha256": actual})
    runtime_checks = []
    runtime_root = ROOT / "experiments/runtime-contract-2026-10-03"
    for row in load(runtime_root / "manifest.json")["artifacts"]:
        actual = digest(runtime_root / row["path"])
        assert actual == row["sha256"]
        runtime_checks.append({"path": (runtime_root / row["path"]).relative_to(ROOT).as_posix(), "sha256": actual})
    receipt = {
        "schema_version": 1, "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "plan_sha256": digest(HERE / "PLAN.md"), "inventory_entries": inventory["entries"],
        "inventory_source_checks": checks, "source_refs": [{"path": path, "sha256": digest(ROOT / path)} for path in inputs],
        "exclusion_sources_reconciled": True, "excluded_task_ids": sorted(excluded),
        "consumption_sources": ledger_summaries, "known_consumed_task_ids": sorted(consumed),
        "selected_ledger_summaries": selected_ledger,
        "design_exposed_task_ids": sorted({entry["task_id"] for entry in inventory["entries"]}),
        "fresh_validation_eligibility": "UNAVAILABLE: no qualified metadata-only holdout-exclusion/consumption attestation export identified",
        "holdout_content_opened": False, "raw_task_dataset_opened": False,
        "protected_files": protected, "runtime_artifacts": runtime_checks,
    }
    with (HERE / "frozen-inputs.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"inventory_hash_checks": len(checks), "protected_checks": len(protected),
                      "runtime_artifact_checks": len(runtime_checks), "consumption_sources": ledger_summaries,
                      "excluded_count": len(excluded), "design_exposed_task_ids": receipt["design_exposed_task_ids"]}, indent=2))


if __name__ == "__main__":
    main()
