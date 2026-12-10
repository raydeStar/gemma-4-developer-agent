"""Freeze a previously exposed, contamination-safe research subset."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "experiments/downstream-audit-2026-10-03"
DENIED = ("fastapi_14482", "quarantine", "reference_patch", "test_patch", "holdout")


def digest(path):
    relative = path.resolve().relative_to(ROOT.resolve()).as_posix()
    if any(term in relative.lower() for term in DENIED) or relative.startswith("official/competition/"):
        raise ValueError("Protected research material: " + relative)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    prior = load(OLD / "frozen-inputs.json")
    manifest = load(OLD / "manifest.json")
    checks = []
    for group in ["inventory_source_checks", "source_refs", "protected_files", "runtime_artifacts"]:
        for ref in prior[group]:
            assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
        checks.append({"group": group, "checked": len(prior[group]), "mismatches": 0})
    for ref in manifest["artifacts"]:
        assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
    checks.append({"group": "downstream_study_artifacts", "checked": len(manifest["artifacts"]), "mismatches": 0})
    policy = load(ROOT / "experiments/process-v1/policy.json")
    exclusions = set(prior["excluded_task_ids"]) | set(policy["excluded_task_ids"])
    ledger_paths = sorted((ROOT / "experiments").rglob("ledger.jsonl"))
    assert [path.relative_to(ROOT).as_posix() for path in ledger_paths] == [
        "experiments/ledger.jsonl", "experiments/quick-v1/ledger.jsonl"]
    consumed, ledgers = set(), []
    for path in ledger_paths:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        consumed.update(row["task_id"] for row in rows)
        ledgers.append({"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path), "row_count": len(rows)})
    selected = [row for row in prior["inventory_entries"] if row["task_id"] in [
        "rich_4006", "rich_3934", "rich_4077", "fastapi_14786"]]
    assert len(selected) == 6 and all(row["task_id"] in consumed and row["task_id"] not in exclusions for row in selected)
    frozen = {"schema_version": 1, "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
              "plan_sha256": digest(HERE / "PLAN.md"), "prior_checks": checks,
              "prior_freeze_sha256": digest(OLD / "frozen-inputs.json"),
              "prior_manifest_sha256": digest(OLD / "manifest.json"),
              "prior_manifest_path": "experiments/downstream-audit-2026-10-03/manifest.json",
              "consumption_sources": ledgers, "excluded_task_ids": sorted(exclusions),
              "selected_runs": selected, "design_exposed_task_ids": prior["design_exposed_task_ids"],
              "new_design_task_ids": [], "fresh_tasks_selected": 0, "holdout_content_opened": False,
              "eligibility_attestation": None, "scope": "Already-consumed trajectories; no admission or launch permission"}
    with (HERE / "frozen-inputs.json").open("x", encoding="utf-8") as output:
        json.dump(frozen, output, indent=2)
        output.write("\n")
    print("Frozen six consumed runs across four tasks. The seals remain intact.")


if __name__ == "__main__":
    main()
