"""Synthetic CPU-only evidence tests; no real tasks, inference, Docker or network."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

from promotion_gate import POLICY_PATH, ROOT, STATUS_PATH, digest, evaluate, fingerprint
from submit_qualified_candidate import submit


class Fixture:
    """Entirely invented task IDs, traces, verdicts and runtime identities."""

    def __init__(self, root):
        self.root = root
        self.policy = json.loads((ROOT / POLICY_PATH).read_text())
        self.write(POLICY_PATH, self.policy)
        rubric = b"synthetic rubric, not real admission"
        (root / "CONFIDENCE_RUBRIC.md").write_bytes(rubric)
        self.policy["confidence_rubric_sha256"] = digest(rubric)
        self.write(POLICY_PATH, self.policy)
        self.baseline = {"agent.yaml": digest(b"synthetic B00"), "eval_config.yaml": digest(b"synthetic eval")}
        self.candidate = {"agent.yaml": digest(b"synthetic candidate"), "eval_config.yaml": self.baseline["eval_config.yaml"]}
        self.write(STATUS_PATH, {"retained_baseline": {"agent_sha256": self.baseline["agent.yaml"], "public_score": 0.12},
                                 "rejected_candidates": []})
        directory = root / "submissions/e0-neutral"
        directory.mkdir(parents=True)
        (directory / "agent.yaml").write_bytes(b"synthetic B00")
        (directory / "eval_config.yaml").write_bytes(b"synthetic eval")
        source = self.write(self.policy["mandatory_exclusion_source"], {"excluded_task_ids": ["synthetic_retired"]})
        runtime = self.write("metadata/runtime.json", {"profile": "synthetic-only"})
        evaluator = self.write("metadata/evaluator.json", {"profile": "synthetic-only"})
        self.tasks = [f"synthetic_screen_{n}" for n in range(2)] + [f"synthetic_validation_{n}" for n in range(6)]
        self.eligibility = {"reviewed": True, "reviewer": "synthetic reviewer", "holdout_excluded": True,
                            "all_current_ledgers_reconciled": True, "reviewed_at_utc": "2026-01-01T00:00:00Z",
                            "sources": [source], "excluded_task_ids": [], "tasks": [
                                {"task_id": task, "repository": "synthetic_repo_" + str(i % 2),
                                 "task_type": "existing" if i % 2 else "new", "allowed": True,
                                 "holdout": False, "used_for_design": False, "fresh_for_validation": True}
                                for i, task in enumerate(self.tasks)]}
        eligibility = self.write("metadata/eligibility.json", self.eligibility)
        self.plan = {"schema_version": 1, "created_at_utc": "2026-01-01T00:01:00Z",
                     "policy_sha256": self.ref(POLICY_PATH)["sha256"], "hypothesis": "synthetic hypothesis",
                     "mechanism_count": 1, "confidence": {"scores": [4, 4, 4, 3, 3], "hard_disqualifiers": [],
                                                          "rubric_sha256": digest(rubric)},
                     "baseline_files": self.baseline, "candidate_files": self.candidate,
                     "runtime": runtime, "evaluator": evaluator, "eligibility": eligibility,
                     "design_task_ids": [], "stages": {}}
        for stage, tasks in (("screen", self.tasks[:2]), ("validation", self.tasks[2:])):
            order = []
            for trial in (1, 2):
                for i, task in enumerate(tasks):
                    arms = ["baseline", "candidate"] if (i + trial) % 2 else ["candidate", "baseline"]
                    order.extend({"task_id": task, "arm": arm, "trial": trial} for arm in arms)
            self.plan["stages"][stage] = {"task_ids": tasks, "order": order}
        self.plan_path = root / "plan.json"
        self.write("plan.json", self.plan)
        plan_hash = digest(self.plan_path.read_bytes())
        self.evidence = {"schema_version": 1, "plan_sha256": plan_hash, "runs": [], "reviews": {}}
        epoch = datetime(2026, 1, 1, 0, 2, tzinfo=timezone.utc)
        seq = 0
        for stage in ("screen", "validation"):
            for scheduled in self.plan["stages"][stage]["order"]:
                seq += 1
                task, arm, trial = (scheduled[x] for x in ("task_id", "arm", "trial"))
                run_id = f"synthetic-run-{seq}"
                win_task = task == self.tasks[0] or task in self.tasks[2:4]
                passed = not (arm == "baseline" and win_task)
                binding = self.write(f"metadata/{run_id}-binding.json", {
                    "plan_sha256": plan_hash, "stage": stage, **scheduled,
                    "artifact_files": self.candidate if arm == "candidate" else self.baseline,
                    "runtime_sha256": runtime["sha256"], "evaluator_sha256": evaluator["sha256"],
                    "started_at_utc": (epoch + timedelta(seconds=seq * 3)).isoformat(),
                    "finished_at_utc": (epoch + timedelta(seconds=seq * 3 + 1)).isoformat()})
                verdict = self.write(f"metadata/{run_id}-verdict.json", {
                    "outcome": "one-task-completed", "modelDeliveryQualified": True, "physicalUsageComplete": True,
                    "physicalRequests": 2, "elapsed_seconds": 1, "modelProtocolFailure": False,
                    "contextLimitFailure": False, "outputLimitHits": 0,
                    "result": {"instance_id": task, "resolved": passed, "test_exit_code": 0 if passed else 1}})
                verifier = self.write(f"metadata/{run_id}-verifier.json", {"qualified": True, "task_id": task,
                                                                          "evaluator_sha256": evaluator["sha256"]})
                trace = self.write(f"metadata/{run_id}-trace.json", {"synthetic_event": seq})
                usage = self.write(f"metadata/{run_id}-usage.json", {"measurement": "observed", "run_id": run_id,
                    "trace_sha256": trace["sha256"], "wall_seconds": 1, "physical_model_calls": 2, "completion_tokens": 10})
                self.evidence["runs"].append({"run_id": run_id, "stage": stage, **scheduled, "binding": binding,
                    "verdict": verdict, "verifier": verifier, "trace": trace, "usage": usage, "status": "PASS" if passed else "FAIL",
                    "metrics_measured": True, "metrics": {"wall_seconds": 1, "physical_model_calls": 2, "completion_tokens": 10},
                    "anomalies_reviewed": True})
        for name in ("mechanism", "fidelity"):
            review = {"accepted": True, "reviewer": "synthetic reviewer", "candidate_fingerprint": fingerprint(self.candidate),
                      "reviewed_at_utc": "2026-01-01T01:00:00Z", "findings": ["synthetic evidence only"],
                      "counterexamples_reviewed": True, "claims_match_observed_behavior": True,
                      "covered_task_ids": self.tasks, "limitations": "synthetic local profile is not hosted parity",
                      "trace_refs": [{"trace": r["trace"], "events": [1]} for r in self.evidence["runs"]
                                     if r["stage"] == "validation" and r["task_id"] in self.tasks[2:4]]}
            self.evidence["reviews"][name] = self.write(f"metadata/{name}.json", review)
        self.archive = root / "submission.zip"
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("agent.yaml", b"synthetic candidate")
            archive.writestr("eval_config.yaml", b"synthetic eval")
        self.evidence["compile_receipt"] = self.write("metadata/compile.json", {
            "compiled": True, "archive_sha256": digest(self.archive.read_bytes()), "member_sha256": self.candidate})
        self.evidence_path = root / "evidence.json"
        self.save()

    def write(self, relative, value):
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, indent=2), encoding="utf-8")
        return self.ref(relative)

    def ref(self, relative):
        return {"path": str(relative).replace("\\", "/"), "sha256": digest((self.root / relative).read_bytes())}

    def mutate_ref(self, ref, change):
        value = json.loads((self.root / ref["path"]).read_text())
        change(value)
        ref.update(self.write(ref["path"], value))

    def save(self):
        self.write("evidence.json", self.evidence)

    def refreeze(self):
        """Rebind synthetic fixtures only; never repair real post-run plans this way."""
        self.write("plan.json", self.plan)
        value = digest(self.plan_path.read_bytes())
        self.evidence["plan_sha256"] = value
        for row in self.evidence["runs"]:
            self.mutate_ref(row["binding"], lambda x: x.update(plan_sha256=value))

    def assess(self):
        self.save()
        return evaluate(self.plan_path, self.evidence_path, self.archive, self.root)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.f = Fixture(Path(self.temp.name))

    def blocked(self):
        result = self.f.assess()
        self.assertEqual(result["decision"], "BLOCKED", result)
        self.assertTrue(result["blockers"])
        self.assertFalse(result["promotion_review_ready"])

    def test_complete_repeated_disjoint_evidence(self):
        result = self.f.assess()
        self.assertEqual(result["decision"], "READY_FOR_HOSTED_EXPERIMENT", result)
        self.assertEqual(result["stages"]["validation"]["distinct_tasks"], 6)
        self.assertEqual(result["stages"]["validation"]["paired_trials"], 12)
        self.assertEqual(len(result["stages"]["validation"]["stable_win_tasks"]), 2)
        self.assertFalse(result["automatic_promotion"])

    def test_missing_validation(self):
        self.f.evidence["runs"] = self.f.evidence["runs"][:8]
        self.blocked()

    def test_unrelated_traces_do_not_support_validation_mechanism(self):
        self.f.mutate_ref(self.f.evidence["reviews"]["mechanism"], lambda x: x.update(
            trace_refs=[{"trace": r["trace"], "events": [1]} for r in self.f.evidence["runs"][:2]]))
        self.blocked()

    def test_candidate_only_traces_do_not_establish_behavior_change(self):
        candidate_paths = {r["trace"]["path"] for r in self.f.evidence["runs"] if r["arm"] == "candidate"}
        self.f.mutate_ref(self.f.evidence["reviews"]["mechanism"], lambda x: x.update(
            trace_refs=[ref for ref in x["trace_refs"] if ref["trace"]["path"] in candidate_paths]))
        self.blocked()

    def test_contradictory_native_result_is_not_valid_fail(self):
        row = next(r for r in self.f.evidence["runs"] if r["status"] == "FAIL")
        self.f.mutate_ref(row["verdict"], lambda x: x["result"].update(resolved=True))
        self.blocked()

    def test_duplicate_repeat(self):
        self.f.evidence["runs"].append(deepcopy(self.f.evidence["runs"][0]))
        self.blocked()

    def test_reused_trace(self):
        self.f.evidence["runs"][1]["trace"] = self.f.evidence["runs"][0]["trace"]
        self.blocked()

    def test_candidate_drift(self):
        row = next(r for r in self.f.evidence["runs"] if r["arm"] == "candidate")
        self.f.mutate_ref(row["binding"], lambda x: x["artifact_files"].update({"agent.yaml": "a" * 64}))
        self.blocked()

    def test_runtime_drift(self):
        self.f.mutate_ref(self.f.evidence["runs"][0]["binding"], lambda x: x.update(runtime_sha256="a" * 64))
        self.blocked()

    def test_wrong_plan_hash(self):
        self.f.evidence["plan_sha256"] = "a" * 64
        self.blocked()

    def test_artifact_tampering(self):
        ref = self.f.evidence["runs"][0]["verdict"]
        (self.f.root / ref["path"]).write_text("{}")
        self.blocked()

    def test_protected_path(self):
        self.f.evidence["runs"][0]["trace"]["path"] = "quarantine/fastapi_14482/trace.json"
        self.blocked()

    def test_path_escape(self):
        self.f.evidence["runs"][0]["trace"]["path"] = "../outside.json"
        self.blocked()

    def test_error_incomplete_unverified_never_fail(self):
        for status in ("ERROR", "INCOMPLETE", "UNVERIFIED", "banana"):
            with self.subTest(status=status):
                self.f.evidence["runs"][0]["status"] = status
                self.blocked()

    def test_false_pass(self):
        self.f.evidence["runs"][0]["status"] = "PASS"
        self.blocked()

    def test_no_estimated_costs(self):
        self.f.evidence["runs"][0]["metrics_measured"] = False
        self.blocked()

    def test_bad_cost_numbers(self):
        for cost in (None, 0, -1, True, float("nan"), float("inf")):
            with self.subTest(cost=cost):
                self.f.evidence["runs"][0]["metrics"]["completion_tokens"] = cost
                self.blocked()

    def test_regression_hidden_by_net_wins(self):
        row = next(r for r in self.f.evidence["runs"] if r["task_id"] == self.f.tasks[-1] and r["arm"] == "candidate")
        row["status"] = "FAIL"
        self.f.mutate_ref(row["verdict"], lambda x: x["result"].update(resolved=False, test_exit_code=1))
        self.blocked()

    def test_cost_regression(self):
        row = next(r for r in self.f.evidence["runs"] if r["task_id"] == self.f.tasks[-1] and r["arm"] == "candidate")
        row["metrics"]["completion_tokens"] = 50
        self.f.mutate_ref(row["usage"], lambda x: x.update(completion_tokens=50))
        self.blocked()

    def test_wrong_usage_source(self):
        self.f.mutate_ref(self.f.evidence["runs"][0]["usage"], lambda x: x.update(trace_sha256="f" * 64))
        self.blocked()

    def test_overlap_is_not_disjoint_validation(self):
        self.f.plan["stages"]["validation"]["task_ids"][0] = self.f.tasks[0]
        for item in self.f.plan["stages"]["validation"]["order"]:
            if item["task_id"] == self.f.tasks[2]:
                item["task_id"] = self.f.tasks[0]
        self.f.refreeze()
        result = self.f.assess()
        self.assertIn("Screen/validation overlap", result["blockers"])

    def test_design_exposure(self):
        self.f.plan["design_task_ids"] = [self.f.tasks[2]]
        self.f.refreeze()
        self.assertIn("Validation overlaps design history", self.f.assess()["blockers"])

    def test_tiny_repeated_panel_does_not_qualify(self):
        self.f.plan["stages"]["validation"]["task_ids"] = self.f.tasks[2:4]
        self.f.refreeze()
        self.assertIn("validation: insufficient distinct tasks", self.f.assess()["blockers"])

    def test_insufficient_confidence(self):
        self.f.plan["confidence"]["scores"] = [5, 5, 5, 2, 5]
        self.f.refreeze()
        self.assertIn("Confidence admission failed", self.f.assess()["blockers"])

    def test_policy_cannot_change_after_freeze(self):
        self.f.policy["validation_min_tasks"] = 1
        self.f.write(POLICY_PATH, self.f.policy)
        self.assertIn("Policy changed after plan freeze", self.f.assess()["blockers"])

    def test_post_run_plan(self):
        self.f.plan["created_at_utc"] = "2026-01-02T00:00:00Z"
        self.f.refreeze()
        self.blocked()

    def test_unqualified_verifier(self):
        self.f.mutate_ref(self.f.evidence["runs"][0]["verifier"], lambda x: x.update(qualified=False))
        self.blocked()

    def test_protocol_failure(self):
        row = next(r for r in self.f.evidence["runs"] if r["arm"] == "candidate")
        self.f.mutate_ref(row["verdict"], lambda x: x.update(modelProtocolFailure=True))
        self.blocked()

    def test_unknown_source_error_is_not_solver_fail(self):
        self.f.mutate_ref(self.f.evidence["runs"][0]["verdict"], lambda x: x["result"].update(error="Sandbox exploded"))
        self.blocked()

    def test_exclusions_from_ledger_are_additive(self):
        self.f.mutate_ref(self.f.plan["eligibility"], lambda x: x["excluded_task_ids"].append(self.f.tasks[2]))
        self.f.refreeze()
        self.assertIn("validation: excluded/quarantined task", self.f.assess()["blockers"])

    def test_unknown_eligibility(self):
        self.f.mutate_ref(self.f.plan["eligibility"], lambda x: x.update(all_current_ledgers_reconciled=False))
        self.f.refreeze()
        self.blocked()

    def test_one_repository_win_is_not_generalization(self):
        for row in self.f.evidence["runs"]:
            if row["stage"] == "validation" and row["task_id"] == self.f.tasks[3] and row["arm"] == "baseline":
                row["status"] = "PASS"
                self.f.mutate_ref(row["verdict"], lambda x: x["result"].update(resolved=True, test_exit_code=0))
        self.assertIn("Validation gain is too small or concentrated in one repository", self.f.assess()["blockers"])

    def test_counterbalanced_order_required(self):
        for stage in self.f.plan["stages"].values():
            stage["order"].sort(key=lambda x: (x["trial"], x["task_id"], x["arm"]))
        self.f.refreeze()
        self.assertIn("Arm order must be counterbalanced", self.f.assess()["blockers"])

    def test_duplicate_zip_member(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(self.f.archive, "a") as archive:
                archive.writestr("agent.yaml", b"second candidate")
        self.blocked()

    def test_counterexample_review_missing(self):
        self.f.mutate_ref(self.f.evidence["reviews"]["mechanism"], lambda x: x.update(counterexamples_reviewed=False))
        self.blocked()

    def test_compile_wrong_archive(self):
        self.f.mutate_ref(self.f.evidence["compile_receipt"], lambda x: x.update(archive_sha256="a" * 64))
        self.blocked()

    def test_review_for_wrong_candidate(self):
        self.f.mutate_ref(self.f.evidence["reviews"]["fidelity"], lambda x: x.update(candidate_fingerprint="a" * 64))
        self.blocked()

    def test_known_rejected_candidate(self):
        self.f.write(STATUS_PATH, {"rejected_candidates": [{"name": "synthetic rejected", "agent_sha256": self.f.candidate["agent.yaml"],
                              "archive_sha256": digest(self.f.archive.read_bytes())}], "retained_baseline": {}})
        self.blocked()

    def test_hosted_regression_tie_error_and_pending(self):
        for score, status, error in ((0.05, "SubmissionStatus.COMPLETE", ""), (0.12, "SubmissionStatus.COMPLETE", ""),
                                      (None, "SubmissionStatus.PENDING", ""), (0.2, "SubmissionStatus.COMPLETE", "resource error")):
            with self.subTest(score=score, status=status):
                self.f.evidence["hosted"] = self.f.write("metadata/hosted.json", {"archive_sha256": digest(self.f.archive.read_bytes()),
                                                       "status": status, "error_description": error, "public_score": score})
                self.blocked()

    def test_hosted_gain_is_review_not_promotion(self):
        self.f.evidence["hosted"] = self.f.write("metadata/hosted.json", {"archive_sha256": digest(self.f.archive.read_bytes()),
            "status": "SubmissionStatus.COMPLETE", "error_description": "", "public_score": 0.13})
        result = self.f.assess()
        self.assertEqual(result["decision"], "READY_FOR_PROMOTION_REVIEW")
        self.assertFalse(result["automatic_promotion"])

    def test_fail_before_api_construction(self):
        self.f.evidence["runs"] = []
        self.f.save()
        with self.assertRaises(ValueError):
            submit(self.f.plan_path, self.f.evidence_path, self.f.archive, digest(self.f.archive.read_bytes()),
                   lambda: self.fail("The butler must not call Kaggle on rejected evidence"), self.f.root)

    def test_authorization_before_api(self):
        with self.assertRaises(ValueError):
            submit(self.f.plan_path, self.f.evidence_path, self.f.archive, "wrong",
                   lambda: self.fail("Unauthorized upload must not contact Kaggle"), self.f.root)

    def test_fake_upload_once_and_receipt(self):
        api = FakeApi()
        args = (self.f.plan_path, self.f.evidence_path, self.f.archive, digest(self.f.archive.read_bytes()), lambda: api, self.f.root)
        result = submit(*args)
        self.assertTrue(result["accepted_upload_confirmed"])
        self.assertFalse(result["hosted_score_confirmed"])
        self.assertEqual(api.uploads, 1)
        self.assertFalse(result["final_selection_changed"])
        with self.assertRaises(ValueError):
            submit(*args)
        self.assertEqual(api.uploads, 1)

    def test_fake_quota_and_pending_blocks(self):
        for api in (FakeApi(allowance=0), FakeApi(pending=True)):
            with self.subTest(api=api):
                with self.assertRaises(ValueError):
                    submit(self.f.plan_path, self.f.evidence_path, self.f.archive, digest(self.f.archive.read_bytes()), lambda: api, self.f.root)
                self.assertEqual(api.uploads, 0)

    def test_fake_ambiguous_upload_never_retries(self):
        api = FakeApi(raise_upload=True)
        args = (self.f.plan_path, self.f.evidence_path, self.f.archive, digest(self.f.archive.read_bytes()), lambda: api, self.f.root)
        result = submit(*args)
        self.assertFalse(result["accepted_upload_confirmed"])
        self.assertEqual(result["exception_type"], "TimeoutError")
        self.assertEqual(api.uploads, 1)
        with self.assertRaises(ValueError):
            submit(*args)
        self.assertEqual(api.uploads, 1)


class FakeApi:
    """Only this in-memory stub is used by uploader tests. No real service exists."""

    def __init__(self, allowance=1, pending=False, raise_upload=False):
        self.allowance, self.raise_upload, self.uploads = allowance, raise_upload, 0
        self.rows = [SimpleNamespace(description="synthetic pending", status="SubmissionStatus.PENDING")] if pending else []

    def authenticate(self):
        pass

    def competition_get_submission_limits(self, competition):
        return SimpleNamespace(num_allowed_now=self.allowance)

    def competition_submissions(self, competition):
        return self.rows

    def competition_submit(self, archive, message, competition, quiet):
        self.uploads += 1
        if self.raise_upload:
            raise TimeoutError("synthetic network failure")
        self.rows.append(SimpleNamespace(ref="synthetic-ref", status="SubmissionStatus.PENDING", public_score="",
                                        error_description="", description=message, date="synthetic"))
        return SimpleNamespace(ref="synthetic-ref", message="Synthetic accepted upload")


if __name__ == "__main__":
    unittest.main()
