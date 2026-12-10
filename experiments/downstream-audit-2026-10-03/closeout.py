"""Final read-only integrity audit; append receipts for this no-go study only."""
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import unittest

from no_go_preflight import HERE, ROOT, check_refs, digest
import test_document


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    with (HERE / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def main():
    frozen = load(HERE / "frozen-inputs.json")
    checks = {}
    for group in ["inventory_source_checks", "source_refs", "protected_files", "runtime_artifacts"]:
        errors = check_refs(ROOT, frozen[group])
        assert not errors, errors
        checks[group] = {"checked": len(frozen[group]), "mismatches": [], "intact": True}
    assert checks["inventory_source_checks"]["checked"] == 56
    assert checks["protected_files"]["checked"] == 91
    assert checks["runtime_artifacts"]["checked"] == 69
    assert digest(HERE / "PLAN.md") == frozen["plan_sha256"]
    audit = load(HERE / "audit-r2.json")
    first = load(HERE / "audit.json")
    assert audit["audit_script_sha256"] == digest(HERE / "audit.py")
    assert first["audit_script_sha256"] == digest(HERE / "audit-r1.py")
    assert audit["frozen_inputs_sha256"] == digest(HERE / "frozen-inputs.json")
    decision = load(HERE / "admission.json")
    assert not check_refs(ROOT, decision["evidence_refs"])
    assert decision["rubric_sha256"] == digest(ROOT / "CONFIDENCE_RUBRIC.md")
    assert decision["policy_sha256"] == digest(ROOT / "experiments/process-v1/policy.json")
    assert decision["decision"] == "NO_GO_INSUFFICIENT_EVIDENCE"
    assert decision["selected_candidate"] is None and decision["package"]["archive"] is None
    assert decision["screen"]["task_ids"] == [] and decision["screen"]["schedule"] == []
    assert decision["validation"]["task_ids"] == [] and not list(HERE.rglob("*.zip"))
    compiler = load(HERE / "compiler-controls.json")
    callback = load(HERE / "callback-controls.json")
    assert compiler["source_sha256"] == digest(HERE / "compiler_controls.py")
    assert callback["source_sha256"] == digest(HERE / "callback_controls.py")
    assert callback["prior_control_receipt_sha256"] == digest(HERE / "compiler-controls.json")
    for name, sha in compiler["wheel_sha256"].items():
        assert digest(ROOT / "experiments/runtime-contract-2026-10-03/wheels-v28" / name) == sha
    tests = load(HERE / "synthetic-test-receipt.json")
    assert tests["successful"] and tests["tests_run"] == 26
    assert not check_refs(ROOT, tests["sources"])
    refusal = load(HERE / "no-go-preflight.json")
    assert refusal["decision"] == "BLOCKED_NO_GO" and refusal["identities_intact"] and not refusal["launch_ready"]
    assert refusal["source_sha256"] == digest(HERE / "no_go_preflight.py")
    assert refusal["admission_sha256"] == digest(HERE / "admission.json")
    assert refusal["frozen_inputs_sha256"] == digest(HERE / "frozen-inputs.json")
    timeline = [json.loads(line) for line in (HERE / "timeline-r2.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(timeline) == 430 and sum(row["stage"] == "terminal_outcome" for row in timeline) == 14
    assert set(frozen["design_exposed_task_ids"]) == {row["task_id"] for row in audit["runs"]}
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(test_document))
    assert result.wasSuccessful() and result.testsRun == 2, stream.getvalue()
    write("document-test-receipt.json", {"schema_version": 1, "tests_run": result.testsRun,
          "successful": True, "output": stream.getvalue(),
          "source_sha256": digest(HERE / "test_document.py"), "document_source_sha256": digest(HERE / "document.py"),
          "report_sha256": digest(HERE / "REPORT-r2.md"), "inference_calls": 0})
    artifacts = [{"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)}
                 for path in sorted(HERE.rglob("*")) if path.is_file() and path.name != "manifest.json"]
    manifest = {"schema_version": 1, "closed_at_utc": datetime.now(timezone.utc).isoformat(),
                "decision": decision["decision"], "acceptance_branch": "EVIDENCE_BACKED_NO_GO",
                "authoritative_report": "experiments/downstream-audit-2026-10-03/REPORT-r2.md",
                "authoritative_audit": "experiments/downstream-audit-2026-10-03/audit-r2.json",
                "admission_sha256": digest(HERE / "admission.json"), "preservation": checks,
                "synthetic_audit_process_tests": {"passed": 26, "failed": 0},
                "synthetic_document_tests": {"passed": 2, "failed": 0},
                "compiler_controls": {"passed": 5, "failed": 1, "original_negative_control_retained": True},
                "explaining_callback_controls": {"passed": 2, "failed": 0},
                "candidate_archive_created": False, "candidate_compiled": False,
                "screen_frozen": False, "validation_reserved": False, "launch_ready": False,
                "inference_calls": 0, "services_started": 0, "docker_tasks": 0,
                "fresh_tasks_consumed": 0, "uploads": 0, "artifacts": artifacts,
                "boundary": "No task-level benefit or hosted parity established. Existing evidence preserved; new dated study only."}
    write("manifest.json", manifest)
    assert not check_refs(ROOT, manifest["artifacts"])
    print(json.dumps({"decision": manifest["decision"], "acceptance": manifest["acceptance_branch"],
          "study_artifacts": len(artifacts), "protected_files": 91, "runtime_artifacts": 69,
          "inventory_refs": 56, "synthetic_audit_process_tests": 26, "synthetic_document_tests": 2,
          "compiler_negative_control_failures_retained": 1, "integrity_mismatches": 0}, indent=2))
    print("Closeout verified. The butler has counted the silver, and left the GPU asleep.")


if __name__ == "__main__":
    main()
