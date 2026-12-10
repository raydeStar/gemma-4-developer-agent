"""CPU-only tests for receipt classification and a partially executed schedule."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import discovery_r2 as d
import launch_r2 as l


class PrefixTests(unittest.TestCase):
    def exercise(self, present, incomplete=()):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            schedule = [{"id": str(i)} for i in range(8)]
            for i in present:
                folder = root / "runs" / str(i)
                folder.mkdir(parents=True)
                if i not in incomplete:
                    (folder / "receipt.json").write_text("{}")
            with patch.object(d, "HERE", root), patch.object(d, "load", return_value={}), patch.object(d, "validate_receipt", side_effect=lambda p, slot, plan: slot):
                return d.observed_prefix(schedule)

    def test_empty_and_every_contiguous_prefix(self):
        for count in range(9):
            self.assertEqual(len(self.exercise(range(count))), count)

    def test_real_gaps_block(self):
        for present in ([1], [0, 2], [0, 1, 3]):
            with self.assertRaisesRegex(ValueError, "Schedule gap"):
                self.exercise(present)

    def test_incomplete_attempt_blocks_without_retry(self):
        with self.assertRaisesRegex(ValueError, "Incomplete attempt"):
            self.exercise([0], incomplete=[0])


class AdjudicationTests(unittest.TestCase):
    def exercise(self, change=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slot = {"id": "synthetic", "task_id": "synthetic", "arm": "b00", "trial": 1}
            plan = {"bundles": {"b00": {"archive": {"sha256": "archive"}, "limits": {"max_time_minutes": 4}}}, "setup_seconds_per_run": 120, "verifier_seconds_per_run": 120, "cleanup_seconds_per_run": 30}
            def save(name, value):
                path = root / name
                path.write_text(json.dumps(value))
                return {"path": str(path), "sha256": d.digest(path)}
            save("discovery-plan.json", plan)
            save("runtime.json", {})
            save("execution-lock.json", {})
            native = {"task_id": "synthetic", "resolved": False, "test_exit_code": 124, "infrastructure_error": None, "returned_patch_sha256": "patch", "submitted_patch_lost": False}
            row = {**slot, "status": "UNVERIFIED", "evidence_complete": True, "phase_overrun": False, "launch_error": None, "returned_patch_sha256": "patch", "physical_requests": 1, "completion_tokens": 3, "evidence_refs": [], "agent_seconds": 1, "setup_seconds": 1, "verifier_seconds": 1, "cleanup_seconds": 1}
            if change:
                change(row, native)
            row["binding"] = save("binding.json", {**slot, "plan_sha256": d.digest(root/"discovery-plan.json"), "runtime_sha256": d.digest(root/"runtime.json"), "execution_lock_sha256": d.digest(root/"execution-lock.json"), "archive_sha256": "archive"})
            row["verifier"] = save("verifier.json", native)
            row["usage"] = save("usage.json", {"complete": True, "physical_requests": 1, "completion_tokens": 3, "requests": []})
            receipt = save("receipt.json", row)
            save("adjudication-r2.json", {"status": "FAIL", "source_receipt": receipt, "basis": []})
            def checked(ref):
                path = Path(ref["path"])
                if d.digest(path) != ref["sha256"]:
                    raise ValueError("Synthetic reference changed")
                return path
            def reference(path):
                return {"path": str(path), "sha256": d.digest(path)}
            with patch.object(d, "HERE", root), patch.object(d, "check_ref", checked), patch.object(d, "reference", reference):
                return d.validate_receipt(root/"receipt.json", slot, plan)

    def test_known_124_failure_is_adjudicated(self):
        self.assertEqual(self.exercise()["status"], "FAIL")

    def test_nonqualifying_evidence_cannot_be_adjudicated(self):
        changes = [lambda r,n: n.update(resolved=True), lambda r,n: n.update(test_exit_code=2), lambda r,n: n.update(infrastructure_error="ConnectionError"), lambda r,n: n.update(submitted_patch_lost=True), lambda r,n: r.update(evidence_complete=False), lambda r,n: r.update(phase_overrun=True), lambda r,n: r.update(launch_error="TimeoutError")]
        for change in changes:
            with self.assertRaises(ValueError):
                self.exercise(change)


class ClassificationTests(unittest.TestCase):
    def test_timeout_failure_infrastructure_and_unknown(self):
        for exit_code, error, expected in ((124, None, "FAIL"), (124, "ConnectionError", "ERROR"), (2, None, "UNVERIFIED")):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root/"binding.json").write_text("{}")
                (root/"returned.patch").write_text("synthetic")
                (root/"capture").mkdir()
                (root/"capture/0001-incoming.body").write_text('{"messages":[{"role":"user"}]}')
                (root/"capture/0001-meta.json").write_text('{"complete":true,"generation_forwarded":true,"usage":{"completion_tokens":3}}')
                native = {"resolved": False, "test_exit_code": exit_code, "termination": "completed", "infrastructure_error": error, "returned_patch_sha256": d.digest(root/"returned.patch"), "agent_seconds": 1, "setup_seconds": 1, "verifier_seconds": 1, "cleanup_seconds": 1}
                (root/"verifier.json").write_text(json.dumps(native))
                ref = lambda p: {"path": str(p), "sha256": d.digest(p)}
                with patch.object(d, "reference", ref), patch.object(l, "reference", ref):
                    row = l.finalize(root, {"arm":"b00"}, {})
                self.assertEqual(row["status"], expected)
                self.assertEqual(row["evidence_complete"], error is None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
