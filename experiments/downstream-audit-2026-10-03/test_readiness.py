"""Synthetic gate and refusal checks. Every fabricated run stays in temporary storage."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

from no_go_preflight import ROOT, assess_admission, check_refs, digest

sys.path.insert(0, str(ROOT / "official/probes"))
from test_promotion_gate import Fixture

GATE_RESULTS = []


class MissingEvidenceGateContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gemma-cpu-gate-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = Fixture(Path(self.temp.name))

    def assess(self, expected):
        result = self.fixture.assess()
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["decision"], expected, result)
        self.assertFalse(result.get("automatic_promotion", False))
        GATE_RESULTS.append({"case": self._testMethodName, "synthetic_only": True,
                             "decision": result["decision"], "blockers": result["blockers"]})
        return result

    def test_complete_synthetic_positive_control(self):
        self.assess("READY_FOR_HOSTED_EXPERIMENT")

    def test_zero_run_evidence_blocks_real_promotion(self):
        self.fixture.evidence["runs"] = []
        result = self.assess("BLOCKED")
        self.assertFalse(result["promotion_review_ready"])
        self.assertTrue(result["blockers"])

    def test_first_panel_cannot_replace_repeat_and_validation(self):
        self.fixture.evidence["runs"] = self.fixture.evidence["runs"][:4]
        result = self.assess("BLOCKED")
        self.assertFalse(result["promotion_review_ready"])

    def test_incomplete_physical_usage_blocks_even_with_passing_label(self):
        row = next(r for r in self.fixture.evidence["runs"] if r["status"] == "PASS")
        self.fixture.mutate_ref(row["verdict"], lambda value: value.update(physicalUsageComplete=False))
        result = self.assess("BLOCKED")
        self.assertFalse(result["promotion_review_ready"])


def synthetic_decision():
    return {"decision": "NO_GO_INSUFFICIENT_EVIDENCE", "admission_minimum": {"total": 18, "dimension": 3},
            "mechanisms": [{"scores": [3, 2, 3, 3, 2], "hard_disqualifiers": []}],
            "selected_candidate": None, "package": {"archive": None},
            "screen": {"task_ids": [], "schedule": []},
            "eligibility": {"holdout_exclusion_attestation": None}, "validation": {"task_ids": []}}


class RefusalPreflightContracts(unittest.TestCase):
    def test_subthreshold_mechanism_blocks_readiness(self):
        result = assess_admission(synthetic_decision())
        self.assertEqual(result["decision"], "BLOCKED_NO_GO")
        self.assertIn("No mechanism satisfies frozen confidence admission", result["blockers"])

    def test_missing_archive_schedule_and_attestation_remain_blockers(self):
        decision = synthetic_decision()
        decision["mechanisms"][0]["scores"] = [4, 4, 4, 3, 3]
        result = assess_admission(decision)
        self.assertFalse(result["launch_ready"])
        self.assertEqual(len(result["blockers"]), 4)

    def test_missing_or_changed_artifact_fails_identity_check(self):
        with tempfile.TemporaryDirectory(prefix="gemma-cpu-identity-") as directory:
            root = Path(directory)
            path = root / "invented.txt"
            path.write_bytes(b"synthetic original")
            ref = {"path": path.name, "sha256": digest(path)}
            self.assertEqual(check_refs(root, [ref]), [])
            path.write_bytes(b"synthetic changed")
            errors = check_refs(root, [ref])
            result = assess_admission(synthetic_decision(), errors)
            self.assertFalse(result["identities_intact"])
            self.assertFalse(result["launch_ready"])

    def test_different_phase_cannot_turn_refusal_into_launcher(self):
        decision = deepcopy(synthetic_decision())
        decision["decision"] = "READY"
        result = assess_admission(decision)
        self.assertEqual(result["decision"], "BLOCKED_UNSUPPORTED_PHASE")
        self.assertFalse(result["launch_ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
