"""Read-only Docker/image/host-storage audit of the frozen collection roster."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil

import docker

from collection_image_identity import verify_image_identity
from recovery_graph_state import source_identities

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "eval/lora/recovery-review-20261012"
ROSTER = BASE / "prospective-roster"
OUT = BASE / "storage-audit-20261013"
GIB = 1024**3


def main():
    hashes = {}
    def read(path, expected=None):
        path = Path(path)
        body = path.read_bytes()
        sha = hashlib.sha256(body).hexdigest()
        if expected is not None and sha != expected:
            raise ValueError("Frozen metadata changed: " + str(path.relative_to(ROOT)))
        hashes[path.relative_to(ROOT).as_posix()] = sha
        return body
    def document(path, expected=None):
        return json.loads(read(path, expected))
    def save(name, value):
        with (OUT/name).open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
    host = document(OUT/"host.json")
    previous = document(BASE/"episode-controller-check-20261013.json")
    for name, expected in previous["source_hashes"].items():
        read(ROOT/name, expected)
    for name, expected in previous["installed_source_identities"].items():
        if hashlib.sha256(Path(importlib.import_module(name).__file__).read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError("Installed source changed: " + name)
    if source_identities() != previous["graph_dependency_identities"]:
        raise ValueError("Installed graph dependency changed")
    index = document(ROSTER/"initial-image-plans-20261012/index.json")
    campaign = document(BASE/"collection-plan-v2-20261013/plan.json")
    read(Path(__file__))
    read(ROOT/"dev/lora/measure_recovery_storage_host.ps1", host["script_sha256"])
    save("start.json", {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "state": "READ_ONLY_STORAGE_AUDIT_STARTED",
        "operations": "Inspect only pinned source image metadata for eleven ready slots; Docker system-df metadata, disk_usage, and already frozen registry manifests. No pulls, saves, layers, container creation, task/evaluator bodies or deletion.",
        "previous_goal_turn": "PROGRESS: ordinary/recovery episode controller and deferred verifier passed13 CPU tests.",
        "frozen_slots": campaign["scheduled_tasks"], "ready_slots": index["prepared_plans"],
    })
    client = docker.from_env(timeout=30)
    rows = []
    try:
        engine = client.info()
        # Project the response; never save image configuration/environment values.
        usage = client.df()
        image_usage = {row["Id"]: row for row in usage.get("Images") or []}
        for task in campaign["roster"]:
            iid = task["task_id"]
            row = {"task_id": iid, "slot": task["slot"], "repository": task["repository"],
                   "initial_control_ready": task["initial_control_ready"]}
            if iid not in index["plan_hashes"]:
                row["state"] = "UNRESOLVED_NO_PREPARATION_PLAN"
                rows.append(row)
                continue
            plan = document(ROSTER/"initial-image-plans-20261012"/(iid+".json"), index["plan_hashes"][iid])
            manifest_bytes = read(ROOT/plan["manifest_path"], plan["manifest_sha256"])
            config = document(ROOT/plan["config_metadata_path"], plan["config_metadata_sha256"])
            manifest = json.loads(manifest_bytes)
            row["source_image"] = plan["source_image"]
            try:
                image = client.images.get(plan["source_image"])  # Read only; never pull.
                identity = verify_image_identity(image.attrs, image_reference=plan["source_image"],
                    manifest_bytes=manifest_bytes, config_metadata=config, expected_workdir=plan["root"],
                    maximum_reported_bytes=plan["maximum_image_bytes"])
                usage_row = image_usage.get(image.id, {})
                row.update(state="PRESENT_PINNED_IMAGE_METADATA_MATCHES",
                    image_id=image.id, reported_bytes=identity["reported_bytes"],
                    rootfs_layers=len(identity["rootfs_diff_ids"]),
                    registry_layer_bytes=sum(layer["size"] for layer in manifest["layers"]),
                    registry_layer_media_types=sorted(set(layer["mediaType"] for layer in manifest["layers"])),
                    system_df_size_bytes=usage_row.get("Size"), system_df_shared_size_bytes=usage_row.get("SharedSize"),
                    system_df_container_count=usage_row.get("Containers"))
            except Exception as exc:
                row.update(state="IMAGE_METADATA_UNAVAILABLE_OR_MISMATCH", exception_type=type(exc).__name__)
            rows.append(row)
        summary = {
            "images_count": len(usage.get("Images") or []),
            "images_reported_total_bytes": usage.get("LayersSize"),
            "containers_count": len(usage.get("Containers") or []),
            "running_containers_count": sum(row.get("State") == "running" for row in usage.get("Containers") or []),
            "container_writable_reported_bytes": sum(row.get("SizeRw", 0) for row in usage.get("Containers") or []),
            "volumes_count": len(usage.get("Volumes") or []),
            "volume_reported_bytes": sum(max(0, row.get("UsageData", {}).get("Size", 0)) for row in usage.get("Volumes") or []),
            "global_metadata_not_a_deletion_allowlist": True,
        }
    finally:
        client.close()
    present = [row for row in rows if row["state"] == "PRESENT_PINNED_IMAGE_METADATA_MATCHES"]
    sizes = [row["reported_bytes"] for row in present]
    full_export_floor = campaign["scheduled_tasks"] * campaign["budget_scenario"]["capsule_export_max_bytes_each"]
    reserve = 32*GIB
    host_free = host["host_volume"]["free_bytes"]
    # Source Size and registry transfer bytes are metadata, not an archive-size
    # bound. Never lower the frozen capsule cap using these smaller numbers.
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(), "state": "STORAGE_CAPACITY_NOT_ADMITTED",
        "host_free_bytes": host_free, "host_free_gib": host_free/GIB,
        "workspace_disk_usage": dict(zip(("total", "used", "free"), shutil.disk_usage(ROOT))),
        "ubuntu_disk_usage": dict(zip(("total", "used", "free"), shutil.disk_usage("/home/raydestar/gemma4-recon"))),
        "docker_root": engine["DockerRootDir"], "docker_storage_driver": engine["Driver"],
        "docker_system_metadata": summary, "tasks": rows,
        "ready_slots": index["prepared_plans"], "frozen_slots": campaign["scheduled_tasks"],
        "pinned_ready_images_present": len(present), "unique_ready_image_ids": len(set(row["image_id"] for row in present)),
        "ready_image_reported_bytes_sum": sum(sizes), "ready_image_reported_bytes_max": max(sizes, default=None),
        "ready_registry_layer_bytes_sum": sum(row["registry_layer_bytes"] for row in present),
        "full_capsule_export_cap_bytes": full_export_floor, "reserve_bytes": reserve,
        "minimum_envelope_before_layers_and_logs_bytes": full_export_floor + reserve,
        "minimum_envelope_shortfall_bytes": max(0, full_export_floor + reserve - host_free),
        "missing_from_minimum_envelope": [
            "New initial prepared-image layers and retained checkpoint layers in Docker.",
            "Docker image-load temporary storage and writable container layers.",
            "Wire bodies, command output, graph copies, initial filesystem inventories and verifier evidence.",
            "Physical allocation overhead and other owner work during the run.",
        ],
        "facts": [
            "Workspace artifacts, Ubuntu VHDX and Docker data VHDX all reside on C:.",
            "WSL virtual filesystem free space does not establish available physical host growth.",
            "Registry compressed layer bytes and Docker's reported Size do not bound complete saved-image archives.",
            "The current controller bounds each capsule export, but has no campaign-wide host storage reservation.",
            "The same source bytes may exist in Docker layers and each independent exported capsule; do not silently assume cross-file deduplication.",
        ],
        "next_actions": [
            "Keep all16 scheduled slots and five unresolved environments explicit; do not shrink or replace them to fit disk.",
            "Add a shared host-storage gate and a concrete campaign retention bound before paid allocation.",
            "Measure actual prepared-image/export footprint in an explicitly admitted live fidelity check, without inferring fit from source Size.",
            "If a smaller lossless representation is implemented, prove identical restored state and preserve all failed/negative evidence before changing the plan.",
            "No cleanup, disk move, compaction or new storage purchase is authorized by this audit.",
        ],
        "prior_workspace_bindings_reverified": len(previous["source_hashes"]),
        "prior_installed_bindings_reverified": len(previous["installed_source_identities"]),
        "source_hashes": hashes, "collection_launchable": False, "containers_created": 0,
        "image_pulls": 0, "image_exports": 0, "model_calls": 0, "paid_calls": 0, "gpu_calls": 0,
        "task_or_evaluator_inputs_opened": 0, "files_deleted": 0, "services_stopped": 0,
        "owner_gpu_hold": "Active", "new_training_admissions": 0,
    }
    save("result.json", result)
    print(json.dumps({key: result[key] for key in (
        "state", "pinned_ready_images_present", "ready_image_reported_bytes_sum",
        "ready_image_reported_bytes_max", "host_free_gib", "minimum_envelope_shortfall_bytes",
        "prior_workspace_bindings_reverified", "collection_launchable")}, indent=2))


if __name__ == "__main__":
    main()
