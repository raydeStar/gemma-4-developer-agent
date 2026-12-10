"""Read-only CPU contract checks for the frozen development experiment."""

from pathlib import Path
import unittest

from bench_campaign import AGENTS, DEV, HOLDOUT, expected_schedule, load_manifest, validate_plan
from bench_ledger import build_row, self_check, summarize, validate_slice
from replay_truncated_loop import FIXTURE, loop_observations


class ExperimentSystemTests(unittest.TestCase):
    def test_slice_is_frozen_and_disjoint(self):
        result = validate_slice()
        self.assertEqual((result["development_tasks"], result["holdout_tasks"]), (10, 4))
        dev = {item["task_id"] for item in load_manifest(DEV)["tasks"]}
        holdout = {item["task_id"] for item in load_manifest(HOLDOUT)["tasks"]}
        self.assertFalse(dev & holdout)
        self.assertNotIn("rich_3894", dev | holdout)

    def test_schedule_is_adjacent_and_alternating(self):
        plan = validate_plan()
        self.assertEqual(plan["run_count"], 20)
        self.assertEqual(plan["schedule"], expected_schedule(plan["stamp"]))
        for index in range(0, 20, 2):
            first, second = plan["schedule"][index:index + 2]
            self.assertEqual(first["task_id"], second["task_id"])
            self.assertEqual({first["arm"], second["arm"]}, set(AGENTS))
            self.assertEqual(first["arm"], "neutral" if index % 4 == 0 else "capped")

    def test_historical_rows_do_not_count_as_development(self):
        self.assertEqual(self_check()["cases"], 2)
        root = Path(__file__).resolve().parents[2]
        neutral = build_row(root / "runs/gguf-smoke-20260925T182020781393Z")
        capped = build_row(root / "runs/gguf-output-cap-20260925T183540969763Z")
        self.assertEqual((neutral["experiment_id"], capped["experiment_id"]),
                         ("CAL-rich3894", "CAL-rich3894"))
        self.assertEqual((neutral["longest_response_tokens"], capped["longest_response_tokens"]),
                         (16384, 1708))
        self.assertEqual((neutral["pass_fail"], capped["pass_fail"]), ("PASS", "PASS"))

    def test_replay_fixture_observation(self):
        prompt = (FIXTURE / "pre-loop-rendered-prompt.txt").read_bytes().decode("utf-8")
        response = (FIXTURE / "runaway-response.txt").read_text(encoding="utf-8")
        self.assertTrue(prompt.endswith(("<|channel>thought\r\n", "<|channel>thought\n")))
        observed = loop_observations(response)
        self.assertEqual(observed["standalone_ellipsis_lines"], 8121)
        self.assertTrue(observed["mentions_missing_success"])

    def test_invalid_verifier_environment_is_excluded_from_solve_rate(self):
        summary = summarize("B00-neutral")
        self.assertEqual(summary["runs"], summary["invalid_runs"] + summary["valid_runs"])
        self.assertEqual(summary["invalid_categories"],
                         {"verifier-environment-missing-dependencies": 1})


if __name__ == "__main__":
    unittest.main()
