"""Cheap scheduler checks: no GPU, Docker, model loading, or campaign writes."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bench_quick


class QuickScreenTests(unittest.TestCase):
    def test_panel_is_fixed_and_outcome_balanced(self):
        schedule = bench_quick.expected_schedule("20260925t000000")
        self.assertEqual([item["task_id"] for item in schedule],
                         ["fastapi_14786", "rich_4077", "fastapi_14482", "rich_3934"])
        self.assertEqual([item["original_first_pass_outcome"] for item in schedule],
                         ["PASS", "PASS", "FAIL", "FAIL"])
        self.assertEqual(len({item["run_name"] for item in schedule}), 4)

    def test_frozen_plan_rejects_input_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            stamp = "20260925t000000"
            plan = {
                "schema_version": 1, "screen_id": "B00-neutral-quick-v1",
                "created_at_utc": "2026-09-25T00:00:00+00:00", "stamp": stamp,
                "purpose": "Post-outcome regression sentinel; not an unbiased solve-rate estimate.",
                "arm": "neutral", "submission": "e0-neutral",
                "experiment_id": "B00-neutral", "trial": 3,
                "wall_allowance_seconds": 1200, "admission_margin_seconds": 60,
                "task_budget": {"agent_minutes": 4, "max_tool_calls": 60,
                                "max_turns": 40, "shell_timeout_seconds": 60,
                                "concurrency": 1},
                "inputs": {"runner_sha256": "original"},
                "schedule": bench_quick.expected_schedule(stamp),
            }
            path.write_text(json.dumps(plan), encoding="utf-8")
            with patch.object(bench_quick, "PLAN", path), patch.object(
                    bench_quick, "expected_inputs", return_value=plan["inputs"]):
                self.assertEqual(bench_quick.validate_plan(), plan)
            with patch.object(bench_quick, "PLAN", path), patch.object(
                    bench_quick, "expected_inputs", return_value={"runner_sha256": "changed"}):
                with self.assertRaisesRegex(ValueError, "inputs changed"):
                    bench_quick.validate_plan()

    def test_status_uses_only_quick_ledger(self):
        plan = {"screen_id": "B00-neutral-quick-v1",
                "schedule": bench_quick.expected_schedule("20260925t000000")}
        first = plan["schedule"][0]
        row = {"run_id": first["run_name"], "screen_outcome": "PASS",
               "full_run_seconds": 125.0}
        with patch.object(bench_quick, "ledger_rows", return_value=[row]):
            result = bench_quick.status(plan)
        self.assertEqual(result["valid_evaluations"], 1)
        self.assertEqual(result["passes"], 1)
        self.assertEqual(result["outcomes"]["rich_4077"], "NOT_RUN")
        self.assertEqual(result["next"], "rich_4077")

    def test_budget_stops_before_fourth_admission(self):
        schedule = bench_quick.expected_schedule("20260925t000000")
        plan = {"screen_id": "B00-neutral-quick-v1", "schedule": schedule}
        rows = [{"run_id": item["run_name"], "screen_outcome": "PASS",
                 "full_run_seconds": seconds}
                for item, seconds in zip(schedule[:3], (300, 300, 350))]
        with tempfile.TemporaryDirectory() as directory, patch.object(
                bench_quick, "ROOT", Path(directory)), patch.object(
                bench_quick, "validate_plan", return_value=plan), patch.object(
                bench_quick, "ledger_rows", return_value=rows), patch.object(
                bench_quick, "gpu_state") as gpu:
            result = bench_quick.advance(4)
        self.assertEqual(result["state"], "admission-budget-exhausted")
        gpu.assert_not_called()

    def test_incomplete_run_is_not_automatically_retried(self):
        schedule = bench_quick.expected_schedule("20260925t000000")
        plan = {"screen_id": "B00-neutral-quick-v1", "schedule": schedule}
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory) / "runs" / schedule[0]["run_name"]
            run_dir.mkdir(parents=True)
            with patch.object(bench_quick, "ROOT", Path(directory)), patch.object(
                    bench_quick, "validate_plan", return_value=plan), patch.object(
                    bench_quick, "ledger_rows", return_value=[]), patch.object(
                    bench_quick, "subprocess") as subprocess_mock:
                with self.assertRaisesRegex(RuntimeError, "without terminal receipt"):
                    bench_quick.advance(1)
            subprocess_mock.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
