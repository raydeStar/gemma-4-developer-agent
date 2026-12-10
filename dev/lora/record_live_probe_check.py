"""Record CPU entrypoint evidence and its unexecuted live Docker proposal."""
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path

from recovery_container_capsule import digest, encode, write_new
from recovery_graph_state import source_identities
import recovery_live_probe as probe


def main():
    base, root = probe.BASE, probe.ROOT
    previous = json.loads((base/"learner-binding-20261013/result.json").read_bytes())
    bindings = {}
    def bind(path, expected=None):
        body = path.read_bytes()
        value = digest(body)
        if expected is not None and value != expected:
            raise ValueError("Prior artifact changed: " + str(path.relative_to(root)))
        bindings[path.relative_to(root).as_posix()] = value
        return body
    for name, expected in previous["source_hashes"].items():
        bind(root/name, expected)
    installed = json.loads((base/"episode-controller-check-20261013.json").read_bytes())
    for name, expected in installed["installed_source_identities"].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected["sha256"]:
            raise ValueError("Installed runner changed: " + name)
    for name, expected in previous["new_compiler_and_model_sources"].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected:
            raise ValueError("Installed compiler changed: " + name)
    if source_identities() != installed["graph_dependency_identities"]:
        raise ValueError("Installed graph dependencies changed")
    for name in ("recovery_live_probe.py", "test_recovery_live_probe.py", "record_live_probe_check.py"):
        bind(root/"dev/lora"/name)
    for suffix in ("first-check", "diagnostic", "second-check", "third-check", "final-check", "proposal"):
        raw = bind(base/("live-cpu-probe-"+suffix+"-20261013.log"))
        if suffix == "final-check":
            log = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
            log = log.replace("\r\n", "\n")
            if "Ran 11 tests" not in log or "\nOK\n" not in log or "FAILED (" in log:
                raise ValueError("Expected eleven passing entrypoint tests")
    plan_raw = bind(probe.PROPOSAL/"plan.json")
    plan = json.loads(plan_raw)
    if plan["sources"] != probe.sources() or probe.DESTINATION.exists() or probe.OPAQUE.exists():
        raise ValueError("Plan changed or real probe execution has already been claimed")
    now = datetime.now(timezone.utc).isoformat()
    result = {
        "at_utc": now, "state": "SYNTHETIC_LIVE_DOCKER_PROBE_READY_AWAITING_OWNER_DECISION",
        "previous_goal_turn": "NO_PROGRESS: evening status report; live state revalidated before preparing this runnable probe.",
        "distinct_cpu_tests_passed": 11, "first_test_run_passed": False,
        "earlier_failures": [
            "Fake container lacked a python command for synthetic setup.",
            "Fake filesystem lacked /tmp for the final verifier."
        ],
        "positive_fixture": {
            "real_git_and_pytest": True, "docker": "fake", "model_responses": "scripted",
            "initial_target_requests": 2, "teacher_requests": 1, "continued_target_requests": 3,
            "f2p_passed": 1, "p2p_passed": 1, "owned_containers_removed": 4,
            "original_source_archive_unchanged": True
        },
        "scope_checks": [
            "Changed sources or engine reject before any output/container.",
            "Insufficient shared-host space and existing output reject before any container.",
            "Original manifest-byte drift fails without preparing an image.",
            "Setup failure removes only the owned builder.",
            "Uncertain removal is not retried and no next container starts.",
            "Missing final storage observation produces a non-success receipt.",
            "IPv4, IPv6 and DNS blocked; local Unix socket remains usable."
        ],
        "plan_sha256": digest(plan_raw), "source_identity": plan["source_identity"],
        "observed_free_bytes_at_proposal": plan["preparation_observation"]["free_bytes"],
        "storage_working_allowance_bytes": plan["working_allowance_bytes"],
        "storage_reserve_bytes": plan["minimum_free_bytes"],
        "export_byte_cap": plan["maximum_capsule_bytes"],
        "storage_allowance_is_not_a_hard_docker_quota": True,
        "real_containers_created": 0, "real_model_calls": 0, "paid_calls": 0,
        "gpu_calls": 0, "real_tasks_consumed": 0, "new_training_admissions": 0,
        "owner_gpu_hold": "Active", "live_probe_authorized": False,
        "collection_campaign_launchable": False,
        "prior_workspace_bindings_reverified": len(previous["source_hashes"]),
        "installed_runner_bindings_reverified": len(installed["installed_source_identities"]),
        "installed_compiler_bindings_reverified": len(previous["new_compiler_and_model_sources"]),
        "source_hashes": bindings,
        "remaining": [
            "Owner decision before real Docker lifecycle probe.",
            "Live target-engine/provider fidelity remains separate and unproven.",
            "Remote campaign lifecycle, actual retention sizing and five environment decisions.",
            "No new recovery training release or improved adapter yet."
        ],
    }
    write_new(probe.PROPOSAL/"result.json", encode(result))
    print(json.dumps({key: result[key] for key in ("state", "distinct_cpu_tests_passed",
        "prior_workspace_bindings_reverified", "plan_sha256", "observed_free_bytes_at_proposal")}))


if __name__ == "__main__":
    main()
