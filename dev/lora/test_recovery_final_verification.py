"""Real Git/pytest over temporary files behind a fake Docker API."""
import os
os.environ.update(OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true",
                  CUDA_VISIBLE_DEVICES="")
import copy
import io
import json
from pathlib import Path
import shlex
import sys
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from swegemma.harness import verification
from recovery_container_capsule import encode
from recovery_final_verification import verify_final_patch, STATE
from recovery_initial_image import prepare_image
from recovery_prepared_runtime import digest
import test_recovery_container_capsule as capsule_fixture
import test_recovery_initial_image as initial_fixture
import test_recovery_prepared_runtime as prepared_fixture
import test_recovery_graph_runtime as graph_runtime_fixture

ROOT = Path(__file__).resolve().parent
VERIFIER_PYTHON = "/home/raydestar/gemma4-recon/.venv-recovery-subtests-20261012/bin/python"
TEST_SCRIPT = (
    "import runpy\n"
    "def test_repaired():\n"
    "    assert runpy.run_path('source.py').get('corrected') is True, 'OPAQUE_F2P_MARKER'\n"
    "def test_kept():\n"
    "    assert runpy.run_path('source.py')['__name__'] == '<run_path>'\n"
)


class VerifierContainer(initial_fixture.BuilderContainer):
    """Map only fixture namespace and Python executable; production has Docker."""
    mode = None
    def physical(self, path):
        if str(path).startswith("/tmp/gemma-final-"):
            return str(self.fullroot / str(path).lstrip("/"))
        return super().physical(path)

    def exec_run(self, command, **kwargs):
        mapped = list(command)
        if "/tmp/gemma-final-" in mapped[-1]:
            mapped[-1] = mapped[-1].replace("/tmp/gemma-final-", str(self.fullroot) + "/tmp/gemma-final-")
            mapped[-1] = mapped[-1].replace("python ", shlex.quote(VERIFIER_PYTHON) + " ")
        final_test = "/verifier.py" in command[-1] and "/config.json" in command[-1]
        if final_test and self.mode in ("timeout", "unknown_exit"):
            self.commands.append((command, kwargs["workdir"]))
            return SimpleNamespace(exit_code=124 if self.mode == "timeout" else None, output=(b"", b""))
        result = super().exec_run(mapped, **kwargs)
        if final_test and self.mode == "missing_report":
            next((self.fullroot/"tmp").glob("gemma-final-*/report.json")).unlink()
        if final_test and self.mode in ("nonce", "provenance"):
            report_path = next((self.fullroot/"tmp").glob("gemma-final-*/report.json"))
            value = json.loads(report_path.read_text())
            if self.mode == "nonce":
                value["nonce"] = "wrong"
            else:
                value["runtime"]["pytest"] = "changed"
            report_path.write_text(json.dumps(value))
        return result

    def put_archive(self, target, data):
        return prepared_fixture.FixtureContainer.put_archive(self, self.physical(target), data)


def prepare_original_fixture(case):
    """Use the real preparation primitive on the untouched synthetic base."""
    (case.fullroot / "tmp").mkdir(exist_ok=True)
    source = case.client.image_map[case.container.attrs["Image"]]
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        archive.add(case.fullroot, arcname="rootfs")
    source.archive = buffer.getvalue()
    source.attrs["Size"] = len(source.archive)
    manifest = encode({"schemaVersion": 2, "config": {"digest": source.id}, "layers": []})
    reference = "fixture/scaleswe@sha256:" + digest(manifest)
    source.attrs["RepoDigests"] = [reference]
    case.client.image_map[reference] = source
    metadata = {"config_sha256": source.id.removeprefix("sha256:"), "os": "linux",
        "architecture": "amd64", "working_dir": str(case.root),
        "rootfs_diff_ids": source.attrs["RootFS"]["Layers"]}
    prep_plan = {"state": "INITIAL_IMAGE_PREPARATION_BOUND_NOT_EXECUTED",
        "task_id": "synthetic_prepared", "root": str(case.root), "base_commit": case.commit,
        "owner": "final-verifier-initial-fixture", "source_image": reference,
        "setup_template_sha256": digest(initial_fixture.TEMPLATE.encode()),
        "source_setup_sha256": digest(initial_fixture.TEMPLATE.replace("BOUND_BASE_COMMIT", case.commit).encode()),
        "maximum_image_bytes": 16*1024*1024, "initial_controls_passed": True,
        "control_receipt_sha256": "synthetic-initial-control"}
    original_create = case.client.create
    def create(image_id, **kwargs):
        value = original_create(image_id, **kwargs)
        value.__class__ = initial_fixture.BuilderContainer
        value.attrs["Image"] = case.client.images.get(image_id).id
        env = dict(item.split("=", 1) for item in value.attrs["Config"]["Env"])
        env.update(kwargs["environment"])
        value.attrs["Config"]["Env"] = [key+"="+item for key, item in env.items()]
        value.attrs["State"]["Status"] = "created"
        return value
    case.client.containers.create = create
    def owned(**kwargs):
        label = kwargs["filters"]["label"]
        key, value = label.split("=", 1)
        return [c for c in case.client.created if not c.removed
                and c.attrs["Config"].get("Labels", {}).get(key) == value]
    case.client.containers.list = owned
    result = prepare_image(case.client, prep_plan, case.directory/"initial-public",
        case.directory/"initial-opaque", reviewed_template=initial_fixture.TEMPLATE,
        manifest_bytes=manifest, config_metadata=metadata, minimum_free_bytes=0)
    case.assertEqual(result["state"], "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED", result)
    case.prepared_receipt = (case.directory/"initial-public/result.json").read_bytes()
    case.prepared_image = (case.directory/"initial-opaque/prepared-image.json").read_bytes()
    case.prepared = result
    case.original_verifier_create = create
    def create_verifier(*args, **kwargs):
        value = create(*args, **kwargs)
        value.__class__ = VerifierContainer
        value.mode = getattr(case, "mode", None)
        return value
    case.client.containers.create = create_verifier
    case.verifier_create = create_verifier


def final_plan(case, patch_bytes, evaluation, terminal):
    result = case.prepared
    return {"state": STATE, "task_id": "synthetic_prepared", "root": str(case.root),
        "base_commit": case.commit, "owner": "independent-verifier-fixture",
        "prepared_image_id": result["prepared_image_id"],
        "prepared_config_sha256": result["prepared_config_sha256"],
        "verification_timeout_seconds": 300, "patch_sha256": digest(patch_bytes),
        "evaluator_inputs_sha256": digest(encode(evaluation)),
        "prepared_receipt_sha256": digest(case.prepared_receipt),
        "prepared_image_identity_sha256": digest(case.prepared_image),
        "terminal_receipt_sha256": digest(terminal),
        "agent_container_ids": [case.container.id],
        "source_hashes": {name: digest((ROOT/name).read_bytes()) for name in (
            "recovery_final_verification.py", "recovery_verification_v2.py", "collection_patch_paths.py",
            "recovery_prepared_runtime.py", "recovery_initial_image.py", "recovery_container_capsule.py")},
        "installed_protection_sha256": digest(Path(verification.__file__).read_bytes())}


class FinalVerificationTests(unittest.TestCase):
    def setUp(self):
        capsule_fixture.CapsuleTests.setUp(self)
        prepare_original_fixture(self)
        (self.root/"source.py").write_text("corrected = True\n")
        self.patch = capsule_fixture.git(self.root, "diff", "--binary")
        capsule_fixture.git(self.root, "checkout", "--", "source.py")
        self.evaluation = {"f2p_ids": ["test_fail_to_pass.py::test_repaired"],
            "p2p_ids": ["test_fail_to_pass.py::test_kept"], "test_patch": "", "test_script": TEST_SCRIPT}
        self.terminal = encode({"state": "SYNTHETIC_TERMINAL", "patch_sha256": digest(self.patch)})
        self.plan = final_plan(self, self.patch, self.evaluation, self.terminal)

    def run_verifier(self):
        with patch.dict(os.environ, {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}):
            result = verify_final_patch(self.client, self.plan, self.directory/"verdict-public",
                self.directory/"verdict-opaque", patch=self.patch, evaluation=self.evaluation,
                prepared_receipt=self.prepared_receipt, prepared_image=self.prepared_image,
                terminal_receipt=self.terminal)
        if result.get("phase") == "baseline-verifier-provenance":
            for filename in (self.directory/"verdict-opaque").glob("*-stderr.bin"):
                if filename.stat().st_size:
                    print("SYNTHETIC_PROVENANCE_DIAGNOSTIC", filename.read_text()[-2500:])
        return result

    def rebind(self):
        self.plan = final_plan(self, self.patch, self.evaluation, self.terminal)

    def test_passing_patch_is_verified_in_a_fresh_container_with_opaque_test_output(self):
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "PASS", result)
        self.assertTrue(result["final_repair_verified"])
        self.assertTrue(result["fresh_evaluator_container"])
        self.assertTrue(result["container_removed"])
        self.assertEqual(result["test_invocations"], 1)
        self.assertEqual((result["f2p_passed"], result["p2p_passed"]), (1, 1))
        self.assertFalse(result["training_admission"])
        self.assertEqual((self.root/"source.py").read_text(), "initial = True\n")
        self.assertFalse((self.root/"test_fail_to_pass.py").exists())
        for file in (self.directory/"verdict-public").iterdir():
            body = file.read_bytes()
            self.assertNotIn(b"OPAQUE_F2P_MARKER", body)
            self.assertNotIn(b"test_repaired", body)
        journal = json.loads((self.directory/"verdict-opaque/journal.json").read_bytes())
        tests = [event for event in journal if event.get("phase") == "final-pytest"]
        self.assertEqual(len(tests), 1)
        self.assertEqual(tests[0]["timeout_seconds"], 300)
        self.assertNotEqual(result["container_id"], self.container.id)

    def test_failing_tests_are_not_repair_success(self):
        self.patch = self.patch.replace(b"+corrected = True", b"+corrected = False")
        self.rebind()
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "FAIL", result)
        self.assertFalse(result["final_repair_verified"])
        self.assertEqual((result["failed"], result["passed"]), (1, 1))
        self.assertTrue(result["container_removed"])

    def test_skipped_test_is_incomplete(self):
        self.evaluation["test_script"] = TEST_SCRIPT.replace(
            "assert runpy.run_path('source.py').get('corrected') is True, 'OPAQUE_F2P_MARKER'",
            "import pytest; pytest.skip('synthetic')")
        self.rebind()
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "INCOMPLETE", result)
        self.assertFalse(result["final_repair_verified"])

    def test_test_patch_is_applied_only_in_the_evaluator(self):
        lines = TEST_SCRIPT.splitlines()
        self.evaluation.update(test_script="", test_patch="diff --git a/test_added.py b/test_added.py\n"
            "new file mode 100644\n--- /dev/null\n+++ b/test_added.py\n@@ -0,0 +1,"+str(len(lines))+" @@\n"+
            "".join("+"+line+"\n" for line in lines),
            f2p_ids=["test_added.py::test_repaired"], p2p_ids=["test_added.py::test_kept"])
        self.rebind()
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "PASS", result)
        self.assertFalse((self.root/"test_added.py").exists())

    def test_protected_candidate_change_is_rejected_without_creating_a_verifier(self):
        self.patch = b"diff --git a/pytest.ini b/pytest.ini\nnew file mode 100644\n--- /dev/null\n+++ b/pytest.ini\n@@ -0,0 +1 @@\n+[pytest]\n"
        self.rebind()
        before = len(self.client.created)
        result = self.run_verifier()
        self.assertEqual(result["state"], "INDEPENDENT_VERIFICATION_STOPPED_NO_RETRY")
        self.assertEqual(len(self.client.created), before)
        self.assertEqual(result["test_invocations"], 0)

    def test_failed_candidate_application_does_not_run_tests(self):
        self.patch = self.patch.replace(b"-initial = True", b"-missing = True")
        self.rebind()
        result = self.run_verifier()
        self.assertEqual(result["phase"], "candidate-apply", result)
        self.assertEqual(result["test_invocations"], 0)
        self.assertTrue(result["container_removed"])

    def test_timeout_is_recorded_once_and_not_a_pass(self):
        self.mode = "timeout"
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "TIMEOUT", result)
        self.assertEqual(result["test_invocations"], 1)
        self.assertFalse(result["final_repair_verified"])
        self.assertTrue(result["container_removed"])

    def test_unknown_exit_does_not_become_zero_or_trigger_a_retry(self):
        self.mode = "unknown_exit"
        result = self.run_verifier()
        self.assertEqual(result["state"], "INDEPENDENT_VERIFICATION_STOPPED_NO_RETRY", result)
        self.assertEqual(result["test_invocations"], 1)
        self.assertTrue(result["container_removed"])

    def test_missing_report_is_an_error(self):
        self.mode = "missing_report"
        result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "ERROR", result)
        self.assertEqual(result["reason"], "MISSING_OR_UNBOUND_REPORT")
        self.assertFalse(result["final_repair_verified"])

    def test_wrong_report_nonce_is_an_error(self):
        self.mode = "nonce"
        result = self.run_verifier()
        self.assertEqual(result["reason"], "MISSING_OR_UNBOUND_REPORT", result)
        self.assertFalse(result["final_repair_verified"])

    def test_changed_runtime_provenance_is_an_error(self):
        self.mode = "provenance"
        result = self.run_verifier()
        self.assertEqual(result["reason"], "VERIFIER_RUNTIME_OR_REPORT_PROVENANCE_CHANGED", result)
        self.assertFalse(result["final_repair_verified"])

    def test_input_binding_and_reference_material_are_rejected_before_execution(self):
        self.plan["patch_sha256"] = "0"*64
        before = len(self.client.created)
        with self.assertRaisesRegex(ValueError, "input changed"):
            self.run_verifier()
        self.assertEqual(len(self.client.created), before)
        self.evaluation["reference_patch"] = "forbidden"
        with self.assertRaisesRegex(ValueError, "without a reference"):
            self.run_verifier()

    def test_duplicate_attempt_directory_cannot_launch_again(self):
        self.run_verifier()
        before = len(self.client.created)
        with self.assertRaises(FileExistsError):
            self.run_verifier()
        self.assertEqual(len(self.client.created), before)

    def test_unknown_cleanup_blocks_success_and_is_not_retried(self):
        removals = []
        def create(*args, **kwargs):
            container = self.verifier_create(*args, **kwargs)
            def remove(**options):
                removals.append(options)
                raise OSError("Synthetic uncertain removal")
            container.remove = remove
            return container
        self.client.containers.create = create
        result = self.run_verifier()
        self.assertEqual(result["state"], "VERIFICATION_CLEANUP_UNCONFIRMED", result)
        self.assertEqual(result["verdict_state"], "PASS")
        self.assertFalse(result["final_repair_verified"])
        self.assertEqual(len(removals), 1)

    def test_journal_failure_still_cleans_up_and_blocks_success(self):
        with patch("recovery_final_verification.preserve_journal", side_effect=OSError("Synthetic disk failure")):
            result = self.run_verifier()
        self.assertEqual(result["state"], "VERIFICATION_EVIDENCE_FAILED", result)
        self.assertTrue(result["container_removed"])
        self.assertFalse(result["final_repair_verified"])

    def test_failed_start_removal_is_not_reloaded_or_repeated(self):
        removals = []
        def create(*args, **kwargs):
            container = self.verifier_create(*args, **kwargs)
            container.changes = [{"Path": "/unexpected", "Kind": 1}]
            original_remove = container.remove
            def remove(**options):
                removals.append(options)
                original_remove(**options)
            def reload():
                if container.removed:
                    raise FileNotFoundError("Container already removed")
            container.remove, container.reload = remove, reload
            return container
        self.client.containers.create = create
        result = self.run_verifier()
        self.assertEqual(result["state"], "INDEPENDENT_VERIFICATION_STOPPED_NO_RETRY", result)
        self.assertTrue(result["container_removed"])
        self.assertEqual(result["test_invocations"], 0)
        self.assertEqual(len(removals), 1)

    def test_empty_patch_remains_unverified_without_a_container(self):
        self.patch = b""
        self.rebind()
        before = len(self.client.created)
        result = self.run_verifier()
        self.assertEqual(result["reason"], "EMPTY_CANDIDATE_PATCH")
        self.assertEqual(result["state"], "NOT_VERIFIED")
        self.assertFalse(result["final_repair_verified"])
        self.assertEqual(len(self.client.created), before)

    def test_evaluator_artifacts_cannot_be_written_into_the_workspace(self):
        before = len(self.client.created)
        with self.assertRaisesRegex(ValueError, "outside the workspace"):
            verify_final_patch(self.client, self.plan, self.directory/"public",
                ROOT/"forbidden-evaluator-fixture", patch=self.patch, evaluation=self.evaluation,
                prepared_receipt=self.prepared_receipt, prepared_image=self.prepared_image,
                terminal_receipt=self.terminal)
        self.assertEqual(len(self.client.created), before)
        self.assertFalse((ROOT/"forbidden-evaluator-fixture").exists())

    def test_failed_subtest_cannot_hide_behind_a_passing_parent_report(self):
        self.evaluation["test_script"] = (
            "def test_repaired(subtests):\n"
            "    for value in range(2):\n"
            "        with subtests.test(value=value):\n"
            "            assert value == 0\n"
            "def test_kept(): assert True\n")
        self.rebind()
        with patch.dict(os.environ, {"PYTEST_PLUGINS": "pytest_subtests.plugin"}):
            result = self.run_verifier()
        self.assertEqual(result["verdict_state"], "FAIL", result)
        self.assertEqual(result["subtest_counts"], {"passed": 1, "failed": 1, "skipped": 0})
        self.assertFalse(result["final_repair_verified"])


class ActualBundleToVerifierTests(unittest.TestCase):
    def test_actual_bundle_recovered_patch_has_an_independent_final_verdict(self):
        graph_runtime_fixture.ActualBundleGraphTests.test_unchanged_bundle_preserves_graph_state_full_prefix_and_remaining_budget(self)
        # The original temporary base is unchanged by its separate restored run.
        self.assertEqual((self.root/"source.py").read_text(), "initial = True\n")
        prepare_original_fixture(self)
        candidate = (self.directory/"continued/agent.patch").read_bytes()
        terminal = (self.directory/"continued/result.json").read_bytes()
        self.assertEqual(digest(candidate), json.loads(terminal)["patch_sha256"])
        evaluation = {"f2p_ids": ["test_fail_to_pass.py::test_repaired"],
            "p2p_ids": ["test_fail_to_pass.py::test_kept"], "test_patch": "", "test_script": TEST_SCRIPT}
        plan = final_plan(self, candidate, evaluation, terminal)
        plan["agent_container_ids"] += [container.id for container in self.client.created
                                        if container.attrs["Config"].get("Labels", {}).get("gemma.recovery.owner") == "resumed"]
        with patch.dict(os.environ, {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}):
            verdict = verify_final_patch(self.client, plan, self.directory/"final-public",
                self.directory/"final-opaque", patch=candidate, evaluation=evaluation,
                prepared_receipt=self.prepared_receipt, prepared_image=self.prepared_image,
                terminal_receipt=terminal)
        self.assertEqual(verdict["verdict_state"], "PASS", verdict)
        self.assertTrue(verdict["final_repair_verified"])
        self.assertEqual(verdict["test_invocations"], 1)
        self.assertFalse(verdict["training_admission"])
        self.assertNotIn(verdict["container_id"], plan["agent_container_ids"])
        print("ACTUAL_BUNDLE_FINAL_VERIFIER_FIXTURE", json.dumps({
            "target_mock_requests": 8, "independent_test_invocations": 1,
            "f2p_passed": verdict["f2p_passed"], "p2p_passed": verdict["p2p_passed"],
            "synthetic_final_repair_verified": verdict["final_repair_verified"],
            "training_admission": verdict["training_admission"]}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
