"""Read-only refusal preflight for this no-go study; there is no execute mode."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_refs(root, refs):
    errors = []
    for ref in refs:
        path = (root / ref["path"]).resolve()
        if not path.is_relative_to(root.resolve()):
            errors.append("Reference escapes study workspace")
        elif not path.is_file() or digest(path) != ref["sha256"]:
            errors.append("Missing or changed artifact: " + ref["path"])
    return errors


def assess_admission(decision, integrity_errors=()):
    blockers = list(integrity_errors)
    minimum = decision["admission_minimum"]
    admitted = [m for m in decision["mechanisms"]
                if sum(m["scores"]) >= minimum["total"]
                and min(m["scores"]) >= minimum["dimension"]
                and not m["hard_disqualifiers"]]
    if not admitted:
        blockers.append("No mechanism satisfies frozen confidence admission")
    if decision["selected_candidate"] is None or not decision["package"]["archive"]:
        blockers.append("No exact candidate archive or candidate compile receipt")
    if not decision["screen"]["task_ids"] or not decision["screen"]["schedule"]:
        blockers.append("No eligible two-repository screen and frozen arm schedule")
    if not decision["eligibility"]["holdout_exclusion_attestation"] or not decision["validation"]["task_ids"]:
        blockers.append("Fresh disjoint validation eligibility and holdout attestation absent")
    # A butler may check the door; this script has deliberately never owned its key.
    blockers.append("This no-go preflight has no launch capability or execution approval")
    return {"schema_version": 1, "decision": "BLOCKED_NO_GO" if decision["decision"].startswith("NO_GO")
            else "BLOCKED_UNSUPPORTED_PHASE", "launch_ready": False, "blockers": blockers,
            "identities_intact": not integrity_errors, "inference_calls": 0,
            "services_started": 0, "docker_tasks": 0, "tasks_consumed": 0, "uploads": 0}


def preflight():
    frozen_path = HERE / "frozen-inputs.json"
    decision_path = HERE / "admission.json"
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    decision = json.loads(decision_path.read_text(encoding="utf-8"))
    refs = frozen["inventory_source_checks"] + frozen["source_refs"] + frozen["protected_files"] + frozen["runtime_artifacts"]
    errors = check_refs(ROOT, refs + decision["evidence_refs"])
    result = assess_admission(decision, errors)
    result.update(checked_at_utc=datetime.now(timezone.utc).isoformat(),
                  frozen_inputs_sha256=digest(frozen_path), admission_sha256=digest(decision_path),
                  source_sha256=digest(Path(__file__)), checked_reference_count=len(refs) + len(decision["evidence_refs"]),
                  output_directory=str(HERE.resolve()),
                  output_contract="stdout only; no directory creation, run destinations or automatic fallback")
    return result


if __name__ == "__main__":
    print(json.dumps(preflight(), indent=2))
    raise SystemExit(2)
