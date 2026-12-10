"""Freeze the actual-bundle graph recovery fixture evidence, without a launch."""
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path

from recovery_graph_state import source_identities, sha

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        value = sha(path.read_bytes())
        if expected is not None and value != expected:
            raise ValueError("Earlier frozen source changed: " + str(path.relative_to(ROOT)))
        hashes[str(path.relative_to(ROOT))] = value
        return value
    previous = BASE / "actual-bundle-audit-20261013/receipt.json"
    bind(previous)
    source = json.loads(previous.read_bytes())
    for path, expected in source["source_hashes"].items():
        bind(ROOT / path, expected)
    for name, identity in source["installed_source_identities"].items():
        if sha(Path(importlib.import_module(name).__file__).read_bytes()) != identity["sha256"]:
            raise ValueError("Installed source changed: " + name)
    for name in ("recovery_graph_state.py", "recovery_graph_runtime.py",
                 "test_recovery_graph_state.py", "test_recovery_graph_runtime.py",
                 "record_graph_state_check.py"):
        bind(ROOT / "dev/lora" / name)
    logs = ("graph-state-first-check-20261013.log", "graph-runtime-first-check-20261013.log",
            "graph-runtime-handoff-check-20261013.log", "graph-runtime-wire-diagnostic-20261013.log",
            "graph-runtime-prefix-check-20261013.log", "graph-combined-check-20261013.log")
    for name in logs:
        bind(BASE / name)
    data = (BASE / logs[-1]).read_bytes()
    log = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
    if "Ran 16 tests" not in log or "\nOK\n" not in log.replace("\r\n", "\n") or "FAILED (" in log:
        raise ValueError("Complete final fixture evidence missing")
    marker = next(line for line in log.splitlines() if line.startswith("ACTUAL_BUNDLE_FIXTURE "))
    fixture = json.loads(marker.split(" ", 1)[1])
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "ACTUAL_BUNDLE_GRAPH_CAPTURE_RESTORE_CONTINUATION_CPU_VERIFIED",
        "previous_goal_turn": "PROGRESS: actual compilation exposed three missing tools and external graph state.",
        "tests": [
            {"scheduled": 12, "passed": 12, "exit_code": 0, "scope": "graph state"},
            {"scheduled": 1, "passed": 0, "failures": 1, "exit_code": 1,
             "cause": "Continuation reused completed prepared setup tracking; no continued request was issued."},
            {"scheduled": 1, "passed": 0, "failures": 1, "exit_code": 1,
             "cause": "Strict wire guard found reordered tool observation JSON; no continued request was issued."},
            {"scheduled": 1, "passed": 0, "failures": 1, "exit_code": 1,
             "cause": "Diagnostic rerun identified nested observation key order changed by canonical capsule JSON."},
            {"scheduled": 1, "passed": 1, "exit_code": 0,
             "change": "Restore observation order from exact captured wire text; comparator remains strict."},
            {"scheduled": 16, "passed": 16, "exit_code": 0},
        ],
        "final_distinct_tests_passed": 16,
        "actual_bundle_fixture": fixture,
        "verified": [
            "All nine tool schemas equal the earlier official installed-compiler export; bundle files remain unchanged.",
            "Three real graph algorithms execute over synthetic graph JSON and float32 NPZ bytes before capture.",
            "Every resolver candidate has bound bytes or explicit absence; precedence, byte caps and symlink rejection are checked.",
            "Each episode gets private copies of pinned installed algorithm modules with fresh graph, embedding and retrieval caches.",
            "Installed global caches are not modified by the private episode algorithms.",
            "Graph calls, output hashes, cache values and LRU order are retained; replay must reproduce outputs and the final cache fingerprint.",
            "Restoration works after the original synthetic host assets are removed, without recreating or modifying those paths.",
            "Changed assets, unbound paths, changed dependency sources, replay mismatch and a wrong capsule/graph binding reject.",
            "Graph receipt identity is covered by the container capsule; corrective context checks the combined binding.",
            "The captured 240-second command default is restored before corrective tools, separately from final verification.",
            "The actual unchanged compiled bundle resumes its full conversation through an actual corrective observation.",
            "Saved canonical metadata cannot reorder model-visible tool-result JSON; exact captured wire text restores nested key order.",
            "Original clock/call limits remain; four initial plus four continued mock requests total eight, teacher action excluded.",
            "Five graph calls total and the teacher edit leave seven counted tools; submission succeeds and owned fixture cleanup completes.",
        ],
        "limitations": [
            "Fake Docker API and scripted HTTPX responses remain; no live Docker or serving-engine fidelity is established.",
            "The synthetic fixture intentionally exercises graph tools despite the bundle discouraging their use; no claim about target behavior.",
            "Real prospective graph assets were not opened or constructed, and availability remains unverified.",
            "Supported graph state uses explicit absolute local paths, at most 64 MiB of source assets and at most 36 executed graph calls.",
            "Cache fingerprints preserve supported values and ordering, not general Python process memory or object identity.",
            "Episode-local cold starts are explicit collection behavior; equivalence to scorer cache initialization is unverified.",
            "Dependency entry-file hashes and versions do not replace the complete serving-environment identity required before collection.",
            "No final repair verification, training admission, teacher call, paid call or real collection launch occurs in these tests.",
            "Independent final verification, live fidelity, engine/teacher/cost admission and five unresolved environments still remain.",
        ],
        "environment_tasks_with_passing_controls": 11, "frozen_environment_tasks": 16,
        "repositories_with_passing_controls": 7, "real_task_tests": 0, "real_containers": 0,
        "model_calls": 0, "paid_calls": 0, "gpu_calls": 0, "new_training_admissions": 0,
        "collection_launchable": False, "owner_gpu_hold": "Active",
        "prior_workspace_bindings_reverified": len(source["source_hashes"]),
        "prior_installed_bindings_reverified": len(source["installed_source_identities"]),
        "installed_source_identities": source["installed_source_identities"],
        "graph_dependency_identities": source_identities(),
        "source_hashes": hashes,
    }
    with (BASE / "graph-state-check-20261013.json").open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps({key: result[key] for key in (
        "state", "final_distinct_tests_passed", "actual_bundle_fixture",
        "prior_workspace_bindings_reverified", "prior_installed_bindings_reverified",
        "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
