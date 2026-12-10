"""Exercise the launch entrypoint with real Git/pytest but fake Docker and HTTP."""
import copy
import io
import json
from pathlib import Path
import socket
import shlex
import sys
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import recovery_episode as original_episode
from recovery_container_capsule import digest, encode
import recovery_live_probe as probe
import test_recovery_container_capsule as capsule_fixture
from test_recovery_episode import EpisodeFixtureContainer


class ProbeContainer(EpisodeFixtureContainer):
    def exec_run(self, command, **kwargs):
        mapped = list(command)
        mapped[-1] = mapped[-1].replace("python -B -I -S", shlex.quote(sys.executable) + " -B -I -S")
        return super().exec_run(mapped, **kwargs)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        capsule_fixture.CapsuleTests.setUp(self)
        source = self.client.image_map[self.container.attrs["Image"]]
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            archive.add(self.fullroot, arcname="rootfs")
        source.archive = buffer.getvalue()
        source.attrs["Size"] = len(source.archive)
        # Deliberately noncanonical JSON: the original manifest bytes must survive.
        manifest = json.dumps({"schemaVersion": 2, "config": {"digest": source.id}, "layers": []}).encode()
        reference = "fixture/source@sha256:" + digest(manifest)
        source.attrs["RepoDigests"] = [reference]
        self.client.image_map[reference] = source
        self.source, self.original_archive = source, source.archive
        original_create = self.client.create
        def create(image, **kwargs):
            value = original_create(image, **kwargs)
            value.__class__ = ProbeContainer
            value.root = value.fullroot/probe.TOY_ROOT.lstrip("/")
            value.root.mkdir(parents=True, exist_ok=True)
            (value.fullroot/"tmp").mkdir(exist_ok=True)
            value.attrs["Image"] = self.client.images.get(image).id
            environment = kwargs["environment"]
            if isinstance(environment, list):
                environment = dict(item.split("=", 1) for item in environment)
            env = dict(item.split("=", 1) for item in value.attrs["Config"]["Env"])
            env.update(environment)
            value.attrs["Config"]["Env"] = [key+"="+item for key, item in env.items()]
            value.attrs["State"]["Status"] = "created"
            return value
        self.client.containers.create = create
        def owned(**kwargs):
            key, value = kwargs["filters"]["label"].split("=", 1)
            return [c for c in self.client.created if not c.removed
                    and c.attrs["Config"].get("Labels", {}).get(key) == value]
        self.client.containers.list = owned
        self.plan = {
            "task_id": probe.TASK, "root": probe.TOY_ROOT, "sources": probe.sources(),
            "engine_identity": probe.engine_identity(self.client),
            "source_image": reference, "source_root": str(self.root),
            "manifest_text": manifest.decode(), "manifest_original_sha256": digest(manifest),
            "config_metadata": {"config_sha256": source.id.removeprefix("sha256:"),
                "os": "linux", "architecture": "amd64", "working_dir": str(self.root),
                "rootfs_diff_ids": source.attrs["RootFS"]["Layers"]},
            "maximum_capsule_bytes": 8*probe.GIB, "minimum_free_bytes": 32*probe.GIB,
            "working_allowance_bytes": 24*probe.GIB}
        self.destination, self.opaque = self.directory/"public", self.directory/"opaque"
        self.free = 100*probe.GIB

    def observe(self):
        return {"free_bytes": self.free, "host_mapping_sha256": "a"*64}

    def run_probe(self):
        with probe.unix_connections_only(), \
             patch.object(original_episode.EpisodeManager, "probe", capsule_fixture.FixtureManager.probe):
            return probe.execute(self.client, self.plan, self.destination, self.opaque, observe=self.observe)

    def test_full_entrypoint_preserves_source_and_verifies_recovery(self):
        result = self.run_probe()
        details = dict(result)
        for path in (self.opaque/"initial/result.json", self.destination/"episode/terminal.json",
                     self.destination/"verification/result.json"):
            if path.exists():
                value = json.loads(path.read_bytes())
                details[str(path)] = {key: value[key] for key in
                    ("state", "reason", "phase", "exception_type", "traceback") if key in value}
        if result["state"] != "SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED":
            for path in (self.opaque/"initial").glob("*-stderr.bin"):
                details[path.name] = path.read_text()[-2000:]
        self.assertEqual(result["state"], "SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED", details)
        self.assertEqual(result["scripted_dispatches"], [2, 1, 3])
        self.assertEqual((result["f2p_passed"], result["p2p_passed"]), (1, 1))
        self.assertEqual(len(self.client.created), 4)
        self.assertTrue(all(c.removed for c in self.client.created))
        self.assertTrue(result["owned_containers_removed"])
        self.assertEqual(self.source.archive, self.original_archive)
        self.assertEqual((self.root/"source.py").read_text(), "initial = True\n")
        self.assertEqual(len(result["export_files"]), 1)
        self.assertFalse(result["training_admission"])
        self.assertEqual((result["real_model_calls"], result["paid_calls"], result["real_tasks_consumed"]), (0, 0, 0))
        self.assertNotEqual(self.client.created[-1].attrs["Image"], self.client.created[-2].attrs["Image"])

    def test_changed_sources_reject_before_creating_output_or_container(self):
        self.plan["sources"]["recovery_episode.py"] = "0"*64
        with self.assertRaisesRegex(ValueError, "source"):
            self.run_probe()
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.client.created, [])

    def test_changed_engine_rejects_before_creating_output_or_container(self):
        self.plan["engine_identity"]["ServerVersion"] = "changed"
        with self.assertRaisesRegex(ValueError, "engine"):
            self.run_probe()
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.client.created, [])

    def test_missing_final_storage_observation_preserves_failure_receipt(self):
        calls = []
        def observe():
            calls.append(True)
            if len(calls) > 1:
                raise OSError("Synthetic measurement unavailable")
            return self.observe()
        self.plan["manifest_text"] += "\n"
        result = probe.execute(self.client, self.plan, self.destination, self.opaque, observe=observe)
        self.assertEqual(result["state"], "SYNTHETIC_PROBE_MEASUREMENT_INCOMPLETE_NO_RETRY")
        self.assertTrue((self.destination/"result.json").exists())
        self.assertEqual(self.client.created, [])

    def test_low_shared_host_capacity_rejects_before_output(self):
        self.free = 55*probe.GIB
        with self.assertRaisesRegex(ValueError, "allowance"):
            self.run_probe()
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.client.created, [])

    def test_existing_destination_cannot_be_retried(self):
        self.destination.mkdir()
        sentinel = self.destination/"keep"
        sentinel.write_text("original")
        with self.assertRaisesRegex(ValueError, "no retry"):
            self.run_probe()
        self.assertEqual(sentinel.read_text(), "original")
        self.assertEqual(self.client.created, [])

    def test_manifest_drift_stops_before_builder(self):
        self.plan["manifest_text"] += "\n"
        result = self.run_probe()
        self.assertEqual(result["state"], "SYNTHETIC_PROBE_FAILED_NO_RETRY")
        self.assertEqual(self.client.created, [])
        self.assertTrue((self.destination/"result.json").exists())

    def test_preparation_failure_removes_owned_builder_once(self):
        with patch.object(probe, "TOY_SETUP", "raise ValueError('synthetic setup failure')"):
            result = self.run_probe()
        self.assertEqual(result["state"], "SYNTHETIC_PROBE_FAILED_NO_RETRY")
        self.assertEqual(len(self.client.created), 1)
        self.assertTrue(result["owned_containers_removed"])
        self.assertEqual(self.source.archive, self.original_archive)

    def test_removal_uncertainty_never_retries_or_starts_next_container(self):
        attempts = []
        def fail_remove(value, **kwargs):
            attempts.append(value.id)
            raise OSError("Synthetic uncertain removal")
        with patch.object(EpisodeFixtureContainer, "remove", fail_remove):
            result = self.run_probe()
        self.assertEqual(result["state"], "SYNTHETIC_PROBE_CLEANUP_UNCONFIRMED_NO_RETRY")
        self.assertEqual(len(self.client.created), 1)
        self.assertEqual(attempts, [self.client.created[0].id])
        self.assertFalse(result["owned_containers_removed"])

    def test_live_ipv4_ipv6_and_dns_are_blocked(self):
        with probe.unix_connections_only():
            for family, address in ((socket.AF_INET, ("127.0.0.1", 1)), (socket.AF_INET6, ("::1", 1))):
                with socket.socket(family, socket.SOCK_STREAM) as connection:
                    with self.assertRaisesRegex(RuntimeError, "network"):
                        connection.connect(address)
            with self.assertRaisesRegex(RuntimeError, "DNS"):
                socket.getaddrinfo("example.invalid", 443)

    def test_unix_socket_remains_available_for_local_docker(self):
        path = str(self.directory/"fake-docker.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(path)
            listener.listen(1)
            with probe.unix_connections_only(), socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.connect(path)
                accepted, _ = listener.accept()
                accepted.close()


if __name__ == "__main__":
    unittest.main()
