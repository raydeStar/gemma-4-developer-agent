"""Record independent final-verifier fixture evidence, preserving prior files."""
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import subprocess

from recovery_graph_state import source_identities
from recovery_prepared_runtime import digest

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"
PYTEST_PYTHON = "/home/raydestar/gemma4-recon/.venv-recovery-subtests-20261012/bin/python"


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        value = digest(path.read_bytes())
        if expected is not None and value != expected:
            raise ValueError("Earlier frozen evidence changed: " + str(path.relative_to(ROOT)))
        hashes[str(path.relative_to(ROOT))] = value
        return value
    previous = BASE / "graph-state-check-20261013.json"
    bind(previous)
    prior = json.loads(previous.read_bytes())
    for path, expected in prior["source_hashes"].items():
        bind(ROOT / path, expected)
    for name, expected in prior["installed_source_identities"].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected["sha256"]:
            raise ValueError("Installed runtime source changed: " + name)
    if source_identities() != prior["graph_dependency_identities"]:
        raise ValueError("Graph dependency identity changed")
    for name in ("recovery_final_verification.py", "test_recovery_final_verification.py",
                 "record_final_verifier_check.py"):
        bind(ROOT / "dev/lora" / name)
    logs = ("final-verifier-first-check-20261013.log",
            "final-verifier-provenance-diagnostic-20261013.log",
            "final-verifier-runtime-check-20261013.log",
            "final-verifier-combined-check-20261013.log")
    for name in logs:
        bind(BASE / name)
    data = (BASE / logs[-1]).read_bytes()
    log = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
    if "Ran 20 tests" not in log or "\nOK\n" not in log.replace("\r\n", "\n") or "FAILED (" in log:
        raise ValueError("Final twenty-test evidence missing")
    marker = next(line for line in log.splitlines() if line.startswith("ACTUAL_BUNDLE_FINAL_VERIFIER_FIXTURE "))
    fixture = json.loads(marker.split(" ", 1)[1])
    probe = """import hashlib,importlib,json,platform
modules={}
for name in ('pytest','_pytest.reports','pytest_subtests.plugin'):
 m=importlib.import_module(name)
 modules[name]={'path':m.__file__,'sha256':hashlib.sha256(open(m.__file__,'rb').read()).hexdigest()}
import pytest
print(json.dumps({'python':platform.python_version(),'pytest':pytest.__version__,'modules':modules}))
"""
    metadata = subprocess.run([PYTEST_PYTHON, "-c", probe], check=True, capture_output=True, text=True)
    pytest_identity = json.loads(metadata.stdout)
    from swegemma.harness import verification
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "INDEPENDENT_FINAL_VERIFIER_CPU_INTEGRATION_VERIFIED",
        "previous_goal_turn": "PROGRESS: unchanged nine-tool bundle passed graph capture/restore and continuation.",
        "tests": [
            {"scheduled": 16, "passed": 4, "failures": 2, "errors": 10, "exit_code": 1,
             "cause": "Fake container used harness Python, which does not have pytest; verifier provenance stopped before tests."},
            {"scheduled": 1, "passed": 0, "errors": 1, "exit_code": 1,
             "cause": "Targeted diagnostic confirmed missing pytest in the fixture executable."},
            {"scheduled": 16, "passed": 16, "exit_code": 0,
             "change": "Fixture uses existing pytest 8.4.2/subtest CPU environment; no installation or production-runtime change."},
            {"scheduled": 20, "passed": 20, "exit_code": 0,
             "change": "Added failed-start cleanup, empty-patch, opaque-storage and failing-subtest checks."},
        ],
        "final_distinct_tests_passed": 20,
        "actual_bundle_fixture": fixture,
        "verified": [
            "Verifier starts a fresh owned container from the bound initial prepared image, not the agent or recovery checkpoint.",
            "Pinned image/configuration, base Git state, no prior writable layer, CPU/memory/no-network/no-device settings are checked.",
            "Candidate bytes, evaluator-only payload, initial preparation/image receipts, terminal artifact and verifier source hashes are bound.",
            "Verifier API accepts no reference solution and rejects protected test/config candidate changes without applying or silently stripping them.",
            "Candidate and test patches require successful check and application; failed application never runs pytest.",
            "Evaluator-only test patch/script uploads occur only in the fresh verifier; raw selectors, report and command output stay outside the workspace.",
            "One pytest invocation uses the fixed 300-second timeout with existing five-second kill grace; simulated timeout is retained separately.",
            "Exact test IDs, nonce, exit code, main/subtest events, skipped/xfail behavior and installed runtime/report provenance determine the verdict.",
            "Failing tests/subtests, skipped tests, missing reports, nonce mismatch, changed provenance and unknown exits never become repair success.",
            "Unknown cleanup or failed evidence persistence revokes repair success; failed-start confirmed removal is not reloaded or repeated.",
            "Empty candidate patches remain explicitly unverified and do not start a container.",
            "The actual bundle fixture's emitted patch receives one independent two-test verdict: one F2P and one P2P pass.",
            "A positive verifier result does not grant training admission; real task eligibility and collection scheduling remain outside this primitive.",
        ],
        "limitations": [
            "Docker API is fake; real temporary Git/pytest/filesystem operations and actual compiled agent with scripted provider are used.",
            "The integrated fixture prepares its verifier image from the unchanged original temporary base after the mocked agent run; this does not prove a live campaign's chronology or initial-image provenance.",
            "Production must reuse the episode's already admitted initial prepared image and preserve its pre-agent provenance.",
            "No real prospective task, hidden/reference patch, model, paid provider, GPU or live Docker lifecycle was exercised.",
            "Timeout handling uses an injected 124 status; this test does not measure a 300-second live wall-clock kill.",
            "This uses the same pinned verifier logic as the earlier controls in a fresh environment; it is not an independent alternative test oracle.",
            "Image file identity and fresh evaluator isolation do not prove that every upstream image lacks answer contamination.",
            "Caller must enforce eligibility, complete episode admission and one-attempt scheduling; this module intentionally has no launch CLI.",
            "Live fidelity, teacher/engine/cost admission and five unresolved frozen environments still precede collection.",
        ],
        "environment_tasks_with_passing_controls": 11, "frozen_environment_tasks": 16,
        "repositories_with_passing_controls": 7, "real_task_tests": 0, "real_containers": 0,
        "model_calls": 0, "paid_calls": 0, "gpu_calls": 0, "new_training_admissions": 0,
        "collection_launchable": False, "owner_gpu_hold": "Active",
        "prior_workspace_bindings_reverified": len(prior["source_hashes"]),
        "prior_installed_bindings_reverified": len(prior["installed_source_identities"]),
        "installed_source_identities": prior["installed_source_identities"],
        "graph_dependency_identities": prior["graph_dependency_identities"],
        "installed_protection_source": {"path": verification.__file__, "sha256": digest(Path(verification.__file__).read_bytes())},
        "fixture_pytest_identity": pytest_identity, "source_hashes": hashes,
    }
    with (BASE / "final-verifier-check-20261013.json").open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps({key: result[key] for key in ("state", "final_distinct_tests_passed",
        "actual_bundle_fixture", "prior_workspace_bindings_reverified",
        "prior_installed_bindings_reverified", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
