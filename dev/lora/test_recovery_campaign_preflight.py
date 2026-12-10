"""Campaign preflight must refuse before a durable task claim or launch."""
from datetime import datetime, timedelta, timezone
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from recovery_container_capsule import digest, encode
import recovery_campaign_preflight as preflight

GIB = preflight.GIB


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "ledger"
        self.now = datetime.now(timezone.utc)
        self.roster = {"selected": [{"instance_id": f"toy_{i}", "repository": f"toy/repo{i//2}",
            "parent_commit": "a"*40, "workdir": "/workspace/toy"} for i in range(16)]}
        self.campaign = {"scheduled_tasks": 16, "scheduled_repositories": 8,
            "budget_scenario": {"capsule_export_max_bytes_each": 8*GIB},
            "roster": [{"task_id": row["instance_id"], "repository": row["repository"], "slot": i+1}
                       for i, row in enumerate(self.roster["selected"])]}
        self.index = {"plan_hashes": {row["instance_id"]: "a"*64 for row in self.roster["selected"]},
                      "unresolved": []}
        self.prepared = {row["instance_id"]: {
            "state": "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED", "cleanup_state": "OWNED_BUILDER_REMOVED",
            "task_id": row["instance_id"], "root": row["workdir"], "base_commit": row["parent_commit"],
            "evaluator_inputs_opened": 0, "tests_run": 0, "files_uploaded": 0,
            "prepared_image_id": "sha256:"+"c"*64, "prepared_image_identity": {"sha256": "d"*64},
            "engine_identity": {"fixture": True}} for row in self.roster["selected"]}
        self.envelope = {name: 4*GIB for name in preflight.EXTRA_BOUNDS}
        self.observation = {"at_utc": self.now.isoformat(), "volume": "C:\\",
            "mount": {"source": "C:\\", "fstype": "9p", "target": "/mnt/c"},
            "host_mapping_sha256": "f"*64, "free_bytes": 200*GIB, "total_bytes": 4*1024*GIB,
            "physical_space_reserved": False}
        self.manifest = {"schema": 1, "campaign": "fixture", "plan_sha256": digest(encode(self.campaign)),
            "admission_sha256": "b"*64, "tasks": [row["instance_id"] for row in self.roster["selected"]],
            "teacher_max_calls": 16, "teacher_cap_usd": "1"}

    def create(self):
        return preflight.create_checked_ledger(self.directory, self.manifest, self.campaign, self.roster,
            self.index, self.prepared, self.envelope, self.observation, host_mapping_sha256="f"*64, now=self.now)

    def reject(self, reason):
        with self.assertRaises(preflight.CampaignNotReady) as caught:
            self.create()
        self.assertIn(reason, caught.exception.receipt["blockers"])
        self.assertFalse(self.directory.exists())
        return caught.exception.receipt

    def test_complete_metadata_creates_one_ordered_empty_ledger_without_launch_authority(self):
        ledger, receipt = self.create()
        self.assertEqual(ledger.snapshot()["scheduled"], 16)
        self.assertEqual(ledger.snapshot()["attempts"], [])
        self.assertEqual(receipt["total_storage_allowance_bytes"], 176*GIB)
        self.assertFalse(receipt["launchable"])
        self.assertTrue(receipt["not_human_authorization"])
        self.assertEqual(ledger.manifest["tasks"], self.manifest["tasks"])

    def test_original_sixteen_cannot_be_silently_reduced(self):
        self.campaign["roster"] = self.campaign["roster"][:11]
        self.campaign["scheduled_tasks"] = 11
        self.reject("FROZEN_ROSTER_OR_ORDER_CHANGED")

    def test_task_reordering_is_not_a_new_permission(self):
        self.campaign["roster"][0], self.campaign["roster"][1] = self.campaign["roster"][1], self.campaign["roster"][0]
        self.reject("FROZEN_ROSTER_OR_ORDER_CHANGED")

    def test_unresolved_controls_stop_before_ledger_creation(self):
        del self.index["plan_hashes"]["toy_3"]
        self.index["unresolved"].append({"task_id": "toy_3"})
        self.reject("INITIAL_CONTROLS_UNRESOLVED")

    def test_control_passes_are_not_prepared_images(self):
        self.prepared = {}
        receipt = self.reject("INITIAL_IMAGES_NOT_PREPARED")
        self.assertEqual(len(receipt["missing_initial_images"]), 16)

    def test_dirty_recovery_checkpoint_cannot_be_an_initial_image(self):
        self.prepared["toy_0"]["state"] = "IDLE_CONTAINER_FILESYSTEM_CONFIG_CAPTURED"
        self.reject("INITIAL_IMAGE_RECEIPT_INVALID")

    def test_unknown_storage_is_not_implicitly_zero(self):
        self.envelope["working_and_import_bytes"] = None
        receipt = self.reject("STORAGE_COMPONENT_BOUNDS_UNKNOWN")
        self.assertIsNone(receipt["total_storage_allowance_bytes"])

    def test_components_share_one_host_allowance(self):
        self.observation["free_bytes"] = 170*GIB
        receipt = self.reject("SHARED_HOST_CAPACITY_INSUFFICIENT")
        self.assertEqual(receipt["retained_exports_plus_reserve_bytes"], 160*GIB)
        self.assertEqual(receipt["total_storage_allowance_bytes"], 176*GIB)

    def test_virtual_filesystem_capacity_cannot_stand_in_for_host(self):
        self.observation["free_bytes"] = 773*GIB
        self.observation["mount"] = {"source": "/dev/sdf", "fstype": "ext4", "target": "/"}
        self.reject("SHARED_HOST_CAPACITY_UNVERIFIED")

    def test_old_or_future_observation_requires_new_measurement(self):
        for offset in (-31, 1):
            self.observation["at_utc"] = (self.now + timedelta(seconds=offset)).isoformat()
            self.reject("HOST_OBSERVATION_STALE_OR_INVALID")

    def test_negative_or_boolean_storage_bounds_are_rejected(self):
        for value in (-1, True, 4.0):
            self.envelope["working_and_import_bytes"] = value
            self.reject("STORAGE_COMPONENT_BOUND_INVALID")

    def test_ledger_order_cannot_diverge_from_passed_preflight(self):
        self.manifest["tasks"].reverse()
        with self.assertRaises(ValueError):
            self.create()
        self.assertFalse(self.directory.exists())

    def test_live_observer_checks_mount_and_bound_vhdx_paths_before_using_free_bytes(self):
        mapping = {"host_volume": {"root": "C:\\"},
            "vhdx_files": [{"path": "C:\\fixture\\docker_data.vhdx", "host_volume_root": "C:\\"}]}
        response = SimpleNamespace(stdout=json.dumps({"filesystems": [self.observation["mount"]]}))
        with patch.object(Path, "is_file", return_value=True), \
             patch.object(preflight.subprocess, "run", return_value=response) as command, \
             patch.object(preflight.shutil, "disk_usage", return_value=SimpleNamespace(free=94*GIB, total=4*1024*GIB)) as usage:
            measured = preflight.observe_shared_host(mapping)
        self.assertEqual(measured["free_bytes"], 94*GIB)
        self.assertEqual(measured["host_mapping_sha256"], digest(encode(mapping)))
        command.assert_called_once()
        usage.assert_called_once_with("/mnt/c")
        response.stdout = json.dumps({"filesystems": [{"source": "/dev/sdf", "fstype": "ext4", "target": "/"}]})
        with patch.object(Path, "is_file", return_value=True), \
             patch.object(preflight.subprocess, "run", return_value=response), \
             patch.object(preflight.shutil, "disk_usage", side_effect=AssertionError("Do not sample wrong volume")):
            with self.assertRaises(ValueError):
                preflight.observe_shared_host(mapping)


if __name__ == "__main__":
    unittest.main()
