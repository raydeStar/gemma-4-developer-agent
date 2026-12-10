"""Compare historical metadata candidates with current exclusions, never load tasks."""
import json
from pathlib import Path
from recover import HERE, ROOT, digest, eligible_metadata, load

SOURCES = ["benchmarks/candidates-v2.json", "benchmarks/dev-v1.json", "benchmarks/dev-v2.json"]


def main():
    frozen = load(HERE / "frozen-inputs.json")
    consumed = set(frozen["consumed_task_ids"])
    exposed = set(frozen["design_exposed_task_ids"])
    excluded = set(frozen["excluded_task_ids"])
    sources, identities = [], {}
    for name in SOURCES:
        path = ROOT / name
        data = load(path)
        rows = data.get("tasks", data.get("candidates", []))
        sources.append({"path": name, "sha256": digest(path), "metadata_rows": len(rows),
                        "scope": "Historical task identity/repository fields only; not a qualified fresh-validation export"})
        for row in rows:
            identity = {key: row[key] for key in ["task_id", "repository"] if key in row}
            assert set(identity) == {"task_id", "repository"}
            task_id = identity["task_id"]
            if task_id in identities:
                assert identities[task_id]["identity"] == identity
                identities[task_id]["source_paths"].append(name)
            else:
                identities[task_id] = {"identity": identity, "source_paths": [name]}
    decisions = []
    for task_id, value in sorted(identities.items()):
        assessment = eligible_metadata(value["identity"], consumed, exposed, excluded, {})
        decisions.append({**assessment, "repository": value["identity"]["repository"], "source_paths": value["source_paths"]})
    filenames = []
    for directory in [ROOT / "experiments", ROOT / "benchmarks", ROOT / "official/probes"]:
        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT).as_posix()
            if any(part.startswith("wheels") or part == "quarantine" or part == "fastapi_14482" for part in path.parts):
                continue
            if any(term in path.name.lower() for term in ["eligib", "attest", "exclu", "split", "consum"]):
                filenames.append(relative)
    value = {"schema_version": 1, "sources": sources, "search_scope": ["experiments", "benchmarks", "official/probes"],
             "eligibility_shaped_filenames": sorted(filenames), "distinct_metadata_task_ids": len(decisions),
             "repository_count": len({row["repository"] for row in decisions}),
             "consumed_or_excluded_tasks": sum(row["task_id"] in consumed or row["task_id"] in excluded for row in decisions),
             "eligible_validation_tasks": sum(row["eligible"] for row in decisions), "tasks": decisions,
             "status": "BLOCKED_NO_ATTESTED_FRESH_COHORT", "opaque_holdout_attestation": None,
             "all_possible_sources_reconciled": False, "known_workspace_ledgers_reconciled": True,
             "raw_task_dataset_opened": False, "holdout_file_opened": False, "fresh_task_content_opened": False,
             "task_ids_reserved": [], "scope_limit": "No claim that eligible exports do not exist outside the searched directories"}
    with (HERE / "eligibility-reconciliation.json").open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2)
        output.write("\n")
    print(json.dumps({key: value[key] for key in ["distinct_metadata_task_ids", "repository_count", "consumed_or_excluded_tasks",
                                                 "eligible_validation_tasks", "status", "eligibility_shaped_filenames"]}, indent=2))
    print("The historical guest list cannot serve as a fresh invitation list.")


if __name__ == "__main__":
    main()
