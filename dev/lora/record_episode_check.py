"""Record CPU episode integration evidence, preserving every diagnostic run."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import re

from recovery_graph_state import source_identities

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"


def main():
    previous_path = BASE / "teacher-ledger-check-20261013.json"
    previous = json.loads(previous_path.read_bytes())
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected is not None and actual != expected:
            raise ValueError("Prior artifact changed: " + str(path.relative_to(ROOT)))
        hashes[path.relative_to(ROOT).as_posix()] = actual
        return actual
    for name, expected in previous["source_hashes"].items():
        bind(ROOT / name, expected)
    bind(previous_path)
    for name, expected in previous["installed_source_identities"].items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError("Installed source changed: " + name)
    if source_identities() != previous["graph_dependency_identities"]:
        raise ValueError("Installed graph dependency changed")
    for name in ("recovery_episode.py", "test_recovery_episode.py", "record_episode_check.py"):
        bind(ROOT / "dev/lora" / name)
    tests = []
    for name, count, failures, errors in (
        ("episode-first-check-20261013.log", 10, 0, 10),
        ("episode-core-check-20261013.log", 2, 2, 0),
        ("episode-core-v2-check-20261013.log", 2, 1, 0),
        ("episode-recovery-diagnostic-20261013.log", 1, 1, 0),
        ("episode-second-check-20261013.log", 10, 4, 0),
        ("episode-third-check-20261013.log", 10, 0, 0),
        ("episode-final-check-20261013.log", 13, 0, 0),
    ):
        path = BASE / name
        bind(path)
        raw = path.read_bytes()
        body = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
        body = body.replace("\r\n", "\n")
        if not re.search(rf"Ran {count} tests? in ", body):
            raise ValueError("Missing exact run count: " + name)
        failed = re.search(r"FAILED \(([^)]+)\)", body)
        counts = dict((key, int(value)) for key, value in re.findall(r"(failures|errors)=(\d+)", failed[1] if failed else ""))
        if (counts.get("failures", 0), counts.get("errors", 0)) != (failures, errors):
            raise ValueError("Unexpected failure count: " + name)
        if not failed and "\nOK\n" not in body:
            raise ValueError("Terminal result missing: " + name)
        tests.append({"log": name, "scheduled": count, "passed": count-failures-errors,
                      "failures": failures, "errors": errors, "exit_code": 1 if failed else 0})
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "ORDINARY_AND_RECOVERY_EPISODE_CONTROLLER_CPU_VERIFIED",
        "previous_goal_turn": "NO_PROGRESS: evening status check verified idle local processes and restated current work. This turn implemented and checked the next available CPU action.",
        "tests": tests, "final_distinct_tests_passed": 13,
        "integration": {
            "ordinary": {"target_requests": 4, "teacher_requests": 0, "declared_tools": 9,
                         "fresh_final_f2p_passed": 1, "fresh_final_p2p_passed": 1},
            "recovery": {"initial_target_requests": 2, "teacher_requests": 1,
                         "continued_target_requests": 3, "total_target_requests": 5,
                         "fresh_final_f2p_passed": 1, "fresh_final_p2p_passed": 1},
            "wrong_patch": {"collection_completed": True, "final_repair_verified": False,
                            "f2p_passed": 0, "p2p_passed": 1},
        },
        "verified": [
            "The original prepared image is built and its builder removed before the first learner request. Final verification uses that same image, never the dirty recovery checkpoint.",
            "Unchanged bf-tools36 bundle compiles and executes its actual nine-tool path through the installed loop; ordinary successes preserve trace, raw requests/responses, patch, graph evidence and command journals without a teacher.",
            "Recovery captures the next request without sending it, restores filesystem and graph state, validates one teacher response, executes its action, and continues with the original remaining allowance.",
            "Only five agent-input fields are accepted. Evaluator contents are absent from collection inputs; their hash is frozen before collection and checked before independent verification.",
            "Durable task claims prevent second attempts through a different output folder. Final verification has its own append-only singleton claim in the same canonical SQLite ledger.",
            "Teacher HTTP failure, rejected corrective edits, cancellation, changed inputs/assets/image identity, changed final patch/evaluator, uncertain cleanup and terminal evidence failure cannot become admitted training examples.",
            "A clean completed collection can independently fail its final repair check. Local action success, final repair success and training admission remain distinct.",
            "Unknown teacher billing retains its full reservation. Cancelled teacher calls propagate after sandbox cleanup and durable terminal recording.",
            "Unconfirmed container removal is attempted once; no second removal or successful cleanup claim follows.",
        ],
        "diagnostics_retained": [
            "First run: ten serialization errors from a frozenset in installed configuration; fixed deterministic recursive serialization.",
            "Core run: two rejections from supplying the verifier module in the exact five-module prepared-runner source map; fixed the caller subset, preserving all source bindings.",
            "Next core and diagnostic: fake Docker commit discarded parent layers after initial-image preparation. The new fixture now retains the complete layer chain; production validation unchanged.",
            "Second full run: six passed/four failed because the older fixture assumed dictionary environment variables. The new fixture normalizes Docker's supported list form without changing runtime code.",
            "Ten-test run passed; then three focused failure cases were added. Final thirteen passed.",
        ],
        "limitations": [
            "No real Docker, model or paid requests. Docker and HTTP are fixtures; SQLite, tokenizers, Git, actual tool code and independent pytest are real CPU operations.",
            "This is one-episode orchestration and a deferred-verification consumer, not a launch CLI or a complete ordered campaign driver.",
            "The campaign caller must prove eligibility/authorization, retain one canonical ledger, and bind the exact compiled model settings. A hash does not authenticate human approval.",
            "Authenticated remote transport, actual provider/template/token fidelity, GPU lifecycle and confirmed paid-runtime deletion remain unimplemented or unverified.",
            "Final verification is callable separately to allow GPU release first. No caller-supplied boolean is treated as proof of GPU deletion.",
            "Filesystem capture does not restore process memory, kernel state, clocks or entropy.",
            "Actual image/capsule storage sizing and five unresolved environments remain open.",
            "No new ordinary-success or corrective training examples were admitted, and no LoRA improvement is established.",
        ],
        "prior_workspace_bindings_reverified": len(previous["source_hashes"]),
        "prior_installed_bindings_reverified": len(previous["installed_source_identities"]),
        "installed_source_identities": previous["installed_source_identities"],
        "graph_dependency_identities": previous["graph_dependency_identities"],
        "environment_tasks_with_passing_controls": 11, "frozen_environment_tasks": 16,
        "repositories_with_passing_controls": 7,
        "real_task_tests": 0, "real_containers": 0, "model_calls": 0, "paid_calls": 0,
        "gpu_calls": 0, "new_training_admissions": 0,
        "collection_launchable": False, "owner_gpu_hold": "Active", "source_hashes": hashes,
    }
    with (BASE / "episode-controller-check-20261013.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write("\n")
    print(json.dumps({key: result[key] for key in (
        "state", "final_distinct_tests_passed", "prior_workspace_bindings_reverified",
        "prior_installed_bindings_reverified", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
