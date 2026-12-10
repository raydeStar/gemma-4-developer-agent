"""Apply campaign preflight to current metadata without creating a live ledger."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path

from recovery_campaign_preflight import EXTRA_BOUNDS, assess_campaign, observe_shared_host
from recovery_container_capsule import digest, encode
from recovery_graph_state import source_identities

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"
ROSTER = BASE / "prospective-roster"
OUT = BASE / "campaign-preflight-20261013"


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        body = path.read_bytes()
        actual = digest(body)
        if expected is not None and actual != expected:
            raise ValueError("Prior source changed: " + str(path.relative_to(ROOT)))
        hashes[path.relative_to(ROOT).as_posix()] = actual
        return body
    def read(path):
        return json.loads(bind(path))
    def save(name, value):
        with (OUT/name).open("x", encoding="utf-8") as output:
            json.dump(value, output, indent=2, sort_keys=True)
            output.write("\n")
    previous = read(BASE/"storage-audit-20261013/result.json")
    for name, expected in previous["source_hashes"].items():
        bind(ROOT/name, expected)
    episode = read(BASE/"episode-controller-check-20261013.json")
    for name, expected in episode["installed_source_identities"].items():
        if digest(Path(importlib.import_module(name).__file__).read_bytes()) != expected["sha256"]:
            raise ValueError("Installed module changed: " + name)
    if source_identities() != episode["graph_dependency_identities"]:
        raise ValueError("Graph dependency changed")
    for name in ("recovery_campaign_preflight.py", "test_recovery_campaign_preflight.py",
                 "record_campaign_preflight.py"):
        bind(ROOT/"dev/lora"/name)
    log = bind(BASE/"campaign-preflight-first-check-20261013.log")
    text = log.decode("utf-16" if log.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8").replace("\r\n", "\n")
    if "Ran 13 tests" not in text or "\nOK\n" not in text or "FAILED (" in text:
        raise ValueError("Expected all13 preflight fixture tests to pass")
    campaign = read(BASE/"collection-plan-v2-20261013/plan.json")
    roster = read(ROSTER/"roster.json")
    index = read(ROSTER/"initial-image-plans-20261012/index.json")
    host = read(BASE/"storage-audit-20261013/host.json")
    preparations = {}
    checked_paths = []
    # Only public result receipts in this collection workspace. Never open
    # agent-input, evaluator-only, test patches, traces or source task bodies.
    for path in sorted(BASE.rglob("result.json")):
        if path.is_symlink():
            raise ValueError("Result receipt symlink requires review")
        value = json.loads(path.read_bytes())
        checked_paths.append(path.relative_to(ROOT).as_posix())
        if isinstance(value, dict) and value.get("state") == "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED":
            bind(path)
            if value["task_id"] in preparations:
                raise ValueError("Multiple prepared-image receipts require explicit selection")
            preparations[value["task_id"]] = value
    envelope = {name: None for name in EXTRA_BOUNDS}
    observation = observe_shared_host(host)
    receipt = assess_campaign(campaign, roster, index, preparations, envelope, observation,
                              host_mapping_sha256=digest(encode(host)))
    expected = {
        "INITIAL_CONTROLS_UNRESOLVED", "INITIAL_IMAGES_NOT_PREPARED",
        "STORAGE_COMPONENT_BOUNDS_UNKNOWN", "SHARED_HOST_CAPACITY_INSUFFICIENT",
    }
    if set(receipt["blockers"]) != expected or len(receipt["missing_initial_images"]) != 16:
        raise ValueError("Current-state findings changed; inspect before recording a conclusion")
    OUT.mkdir(exist_ok=False)
    save("host-observation.json", observation)
    save("preflight.json", receipt)
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "CAMPAIGN_PREFLIGHT_CPU_VERIFIED_CURRENT_PLAN_BLOCKED",
        "previous_goal_turn": "PROGRESS: read-only image/host storage audit proved shared C: capacity and image-size limits.",
        "distinct_cpu_tests_passed": 13, "test_log": "campaign-preflight-first-check-20261013.log",
        "actual_preflight_state": receipt["state"], "actual_blockers": receipt["blockers"],
        "unresolved_controls": receipt["unresolved_controls"],
        "initial_prepared_images_found": len(preparations),
        "public_result_receipts_checked": checked_paths,
        "host_free_bytes": observation["free_bytes"],
        "required_before_other_bounds_bytes": receipt["retained_exports_plus_reserve_bytes"],
        "unknown_storage_components": receipt["unknown_storage_components"],
        "proof": [
            "Current C: drvfs mount is checked before measuring /mnt/c; /home virtual filesystem free space cannot substitute.",
            "Bound VHDX paths must still exist on the same C: mapping. This is not an exhaustive Docker relocation detector.",
            "Capacity observations older than30seconds or in the future fail before ledger creation.",
            "All sixteen ordered slots/eight repositories remain. Unresolved control tasks, missing initial images and dirty checkpoint receipts block.",
            "Capsule retention, prepared/checkpoint additions, temporary imports/writes and other evidence share one host allowance; unknown components do not default to zero.",
            "The checked-ledger constructor enforces these prerequisites before creating SQLite. Passing metadata does not authorize allocation or establish engine fidelity.",
        ],
        "limitations": [
            "The full ordered campaign/remote runtime lifecycle is not yet implemented. Existing lower-level APIs are not a security boundary against a caller bypassing this constructor.",
            "This check observes capacity; it does not physically reserve disk or prevent owner/other-process writes.",
            "The live driver must refresh capacity before each large write/spend and separately verify exact model/provider settings, source state, authorization, prices, quota and shutdown.",
            "Additional storage component bounds remain unknown until measured live fidelity and retention design are approved.",
            "No real initial image has been prepared; eleven passing environment controls do not imply eleven prepared learner images.",
        ],
        "prior_workspace_bindings_reverified": len(previous["source_hashes"]),
        "prior_installed_bindings_reverified": len(episode["installed_source_identities"]),
        "source_hashes": hashes, "actual_campaign_ledgers_created": 0, "actual_task_claims": 0,
        "containers_created": 0, "image_pulls": 0, "image_exports": 0,
        "model_calls": 0, "paid_allocations": 0, "gpu_calls": 0,
        "task_or_evaluator_inputs_opened": 0, "new_training_admissions": 0,
        "collection_launchable": False, "owner_gpu_hold": "Active",
    }
    save("result.json", result)
    print(json.dumps({key: result[key] for key in (
        "state", "distinct_cpu_tests_passed", "actual_blockers", "initial_prepared_images_found",
        "host_free_bytes", "prior_workspace_bindings_reverified", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
