"""Ordered campaign and shared-host capacity checks before creating its ledger.

These checks are necessary execution prerequisites, not proof of authorization,
engine fidelity, provider quality or a storage reservation. They perform no
container, model, remote-allocation, task-body or evaluator operation.
"""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path, PureWindowsPath
import shutil
import subprocess

from recovery_attempts import CampaignLedger, require_sha
from recovery_container_capsule import digest, encode

GIB = 1024**3
EXTRA_BOUNDS = (
    "prepared_image_additions_bytes", "checkpoint_image_additions_bytes",
    "working_and_import_bytes", "other_evidence_bytes",
)


class CampaignNotReady(ValueError):
    def __init__(self, receipt):
        self.receipt = receipt
        super().__init__("Campaign prerequisites failed: " + ", ".join(receipt["blockers"]))


def observe_shared_host(host_mapping):
    """Measure C: via its verified drvfs mount, never Ubuntu's virtual free space."""
    if host_mapping["host_volume"]["root"] != "C:\\":
        raise ValueError("This host mapping must be reviewed before using another volume")
    for row in host_mapping["vhdx_files"]:
        windows = PureWindowsPath(row["path"])
        if windows.drive.upper() != "C:" or row["host_volume_root"].upper() != "C:\\":
            raise ValueError("VHDX storage no longer shares the bound host volume")
        mapped = Path("/mnt/c").joinpath(*windows.parts[1:])
        if not mapped.is_file():
            raise ValueError("A bound VHDX file is missing; refresh the host mapping")
    observed = subprocess.run(
        ["findmnt", "--json", "--target", "/mnt/c", "--output", "SOURCE,FSTYPE,TARGET"],
        check=True, capture_output=True, text=True, timeout=15)
    mounts = json.loads(observed.stdout)["filesystems"]
    if mounts != [{"source": "C:\\", "fstype": "9p", "target": "/mnt/c"}]:
        raise ValueError("Expected the C: drvfs mount; virtual free space is not host capacity")
    usage = shutil.disk_usage("/mnt/c")
    return {
        "at_utc": datetime.now(timezone.utc).isoformat(), "volume": "C:\\",
        "mount": mounts[0], "free_bytes": usage.free, "total_bytes": usage.total,
        "host_mapping_sha256": digest(encode(host_mapping)),
        "physical_space_reserved": False,
    }


def assess_campaign(campaign, roster, initial_index, preparations, envelope, observation, *,
                    host_mapping_sha256, now=None):
    """Validate all scheduled slots and sum retained/working bytes on ONE volume.

    preparations maps task IDs to clean initial-image receipts, not agent inputs.
    Missing fields and unknown component bounds remain explicit blockers.
    """
    now = now or datetime.now(timezone.utc)
    blockers = []
    tasks = roster["selected"]
    ids = [row["instance_id"] for row in tasks]
    repositories = [row["repository"] for row in tasks]
    expected_rows = [{"slot": n + 1, "task_id": row["instance_id"], "repository": row["repository"]}
                     for n, row in enumerate(tasks)]
    actual_rows = [{key: row.get(key) for key in ("slot", "task_id", "repository")}
                   for row in campaign["roster"]]
    if (len(ids) != 16 or len(set(ids)) != 16 or len(set(repositories)) != 8
            or set(Counter(repositories).values()) != {2}
            or campaign["scheduled_tasks"] != 16 or campaign["scheduled_repositories"] != 8
            or actual_rows != expected_rows):
        blockers.append("FROZEN_ROSTER_OR_ORDER_CHANGED")
    ready = set(initial_index["plan_hashes"])
    unresolved = {row["task_id"] for row in initial_index["unresolved"]}
    if ready & unresolved or ready | unresolved != set(ids):
        blockers.append("ENVIRONMENT_PARTITION_CHANGED")
    if unresolved:
        blockers.append("INITIAL_CONTROLS_UNRESOLVED")
    if set(preparations) - set(ids):
        blockers.append("UNSCHEDULED_PREPARATION")
    missing, invalid = [], []
    for task in tasks:
        iid = task["instance_id"]
        prepared = preparations.get(iid)
        if prepared is None:
            missing.append(iid)
            continue
        if (iid not in ready or prepared.get("state") != "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED"
                or prepared.get("cleanup_state") != "OWNED_BUILDER_REMOVED"
                or prepared.get("task_id") != iid or prepared.get("root") != task["workdir"]
                or prepared.get("base_commit") != task["parent_commit"]
                or any(prepared.get(key) != 0 for key in ("evaluator_inputs_opened", "tests_run", "files_uploaded"))
                or not prepared.get("prepared_image_id") or not prepared.get("prepared_image_identity")
                or not prepared.get("engine_identity")):
            invalid.append(iid)
    if missing:
        blockers.append("INITIAL_IMAGES_NOT_PREPARED")
    if invalid:
        blockers.append("INITIAL_IMAGE_RECEIPT_INVALID")
    lower = 16 * campaign["budget_scenario"]["capsule_export_max_bytes_each"] + 32*GIB
    if (campaign["budget_scenario"]["capsule_export_max_bytes_each"] != 8*GIB
            or type(campaign["budget_scenario"]["capsule_export_max_bytes_each"]) is not int):
        blockers.append("CAPSULE_ALLOWANCE_CHANGED")
    if set(envelope) != set(EXTRA_BOUNDS):
        blockers.append("STORAGE_COMPONENT_SET_CHANGED")
    unknown = [name for name in EXTRA_BOUNDS if envelope.get(name) is None]
    invalid_bounds = [name for name in EXTRA_BOUNDS if envelope.get(name) is not None
                      and (type(envelope[name]) is not int or envelope[name] < 0)]
    if unknown:
        blockers.append("STORAGE_COMPONENT_BOUNDS_UNKNOWN")
    if invalid_bounds:
        blockers.append("STORAGE_COMPONENT_BOUND_INVALID")
    total = None if unknown or invalid_bounds or set(envelope) != set(EXTRA_BOUNDS) else lower + sum(envelope.values())
    valid_observation = (
        observation.get("volume") == "C:\\"
        and observation.get("mount") == {"source": "C:\\", "fstype": "9p", "target": "/mnt/c"}
        and observation.get("host_mapping_sha256") == require_sha(host_mapping_sha256)
        and type(observation.get("free_bytes")) is int and observation["free_bytes"] >= 0
        and type(observation.get("total_bytes")) is int
        and observation["total_bytes"] >= observation["free_bytes"]
        and observation.get("physical_space_reserved") is False)
    try:
        observed_at = datetime.fromisoformat(observation["at_utc"])
        age = (now - observed_at).total_seconds()
        fresh = 0 <= age <= 30
    except (KeyError, ValueError, TypeError):
        fresh = False
    if not valid_observation:
        blockers.append("SHARED_HOST_CAPACITY_UNVERIFIED")
    if not fresh:
        blockers.append("HOST_OBSERVATION_STALE_OR_INVALID")
    if valid_observation and observation["free_bytes"] < (total if total is not None else lower):
        blockers.append("SHARED_HOST_CAPACITY_INSUFFICIENT")
    return {
        "at_utc": now.isoformat(),
        "state": "CAMPAIGN_METADATA_PREREQUISITES_PASS" if not blockers else "CAMPAIGN_METADATA_PREREQUISITES_BLOCKED",
        "blockers": blockers, "scheduled_tasks": len(tasks), "scheduled_repositories": len(set(repositories)),
        "ordered_task_ids": ids, "unresolved_controls": [iid for iid in ids if iid in unresolved],
        "missing_initial_images": missing, "invalid_initial_images": invalid,
        "unknown_storage_components": unknown, "invalid_storage_components": invalid_bounds,
        "retained_exports_plus_reserve_bytes": lower, "total_storage_allowance_bytes": total,
        "host_free_bytes": observation.get("free_bytes"),
        "observation_sha256": digest(encode(observation)),
        "input_bindings": {key: digest(encode(value)) for key, value in (
            ("campaign", campaign), ("roster", roster), ("initial_index", initial_index),
            ("preparations", preparations), ("storage_envelope", envelope))},
        "not_human_authorization": True, "physical_space_reserved": False,
        "live_engine_admission": False, "launchable": False,
        "task_claims": 0, "containers_created": 0, "paid_allocations": 0,
    }


def create_checked_ledger(directory, manifest, campaign, roster, initial_index, preparations,
                          envelope, observation, *, host_mapping_sha256, now=None):
    """Fail before even creating the ledger if campaign metadata cannot proceed.

    The live driver must ALSO check authorization, exact engine/provider fidelity,
    prices/allowance and runtime deletion capability before allocating anything.
    Reobserve capacity before each large write/spend; this is not a reservation.
    """
    receipt = assess_campaign(campaign, roster, initial_index, preparations, envelope, observation,
                              host_mapping_sha256=host_mapping_sha256, now=now)
    if receipt["blockers"]:
        raise CampaignNotReady(receipt)
    if (manifest["tasks"] != receipt["ordered_task_ids"]
            or manifest["plan_sha256"] != digest(encode(campaign))):
        raise ValueError("Canonical ledger must preserve this exact campaign and order")
    return CampaignLedger.create(directory, manifest), receipt
