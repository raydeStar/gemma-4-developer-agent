"""CPU tests for the RFT set builder (dev/lora/build_rft_set.py) and the budget rule in export_onpolicy_examples."""
import json
import unittest

from build_rft_set import (build_messages, local_trace, select, served_system, trace_metrics, train_flags,
                           val_tasks)
from export_onpolicy_examples import classify_attempt_examples


def agent(step, name, args, obs, thought="think", prompt=100, completion=10):
    return {"step_id": step, "source": "agent", "message": thought,
            "tool_calls": [{"tool_call_id": f"c{step}", "function_name": name, "arguments": args}],
            "observation": {"content": obs}, "metrics": {"prompt_tokens": prompt, "completion_tokens": completion},
            "extra": {"event_type": "thinking"}}


TRACE = {"steps": [
    {"step_id": 1, "source": "system", "message": "BUNDLE PROMPT"},
    {"step_id": 2, "source": "user", "message": "Fix it.\n- Time allowance: 12.8 minutes\n- Tool calls: 28"},
    agent(3, "run_command", {"command": "git grep -n foo"}, '{"status": "ok", "stdout": ""}', prompt=4000),
    agent(4, "run_command", {"command": "git grep -n foo"}, '{"status": "ok", "stdout": ""}', prompt=4100),
    agent(5, "read_file", {"filepath": "a.py"}, '{"status": "error", "error_type": "FileNotFound"}', prompt=14000),
    agent(6, "run_command", {"command": "python repro.py"}, '{"status": "error", "exit_code": 1}', prompt=6000),
    agent(7, "run_command", {"command": "ls"},
          '{"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (28 calls)"}',
          prompt=6200),
    agent(8, "submit_patch", {}, '{"status": "ok", "patch_size": 10}', prompt=6300),
    {"step_id": 9, "source": "agent", "message": "Done: fixed a.py.", "metrics": {"prompt_tokens": 6400,
                                                                                   "completion_tokens": 20},
     "extra": {"event_type": "final"}},
]}


class BuildRftSetTests(unittest.TestCase):
    def test_budget_refused_call_is_masked_for_any_tool(self):
        def ex(i, name, prev=None):
            msgs = [{"role": "user", "content": "x"}]
            if prev:
                msgs.append({"role": "tool", "tool_call_id": f"t{i - 1}", "content": prev})
            msgs.append({"role": "assistant", "reasoning": "r", "tool_calls": [
                {"id": f"t{i}", "function": {"name": name, "arguments": "{}"}}]})
            return {"messages": msgs}
        budget = '{"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted"}'
        got = [c["skip_reason"] for c in classify_attempt_examples(
            [ex(1, "run_command"), ex(2, "submit_patch", prev=budget)])]
        self.assertEqual(got, ["budget_exceeded", None])

    def test_messages_use_served_system_and_hosted_time(self):
        system = served_system("BUNDLE PROMPT\n", "SKILLS")
        self.assertEqual(system, 'You are an agent. Your internal name is "swe_agent".\n\nBUNDLE PROMPT\n\n\nSKILLS')
        msgs = build_messages(TRACE, system)
        self.assertEqual(msgs[0]["content"], system)
        self.assertIn("Time allowance: 8 minutes", msgs[1]["content"])
        self.assertNotIn("12.8", msgs[1]["content"])
        self.assertEqual(msgs[-1]["role"], "assistant")
        self.assertEqual(msgs[-1]["content"], "Done: fixed a.py.")

    def test_flags_mask_repeat_error_budget_but_keep_shell_failure_and_final(self):
        msgs = build_messages(TRACE, "SYS")
        flags, reasons = train_flags(msgs)
        asst = [(m["tool_calls"][0]["function"]["name"] if m.get("tool_calls") else "final", f)
                for m, f in zip(msgs, flags) if m["role"] == "assistant"]
        self.assertEqual(asst, [("run_command", True), ("run_command", False), ("read_file", False),
                                ("run_command", True), ("run_command", False), ("submit_patch", True),
                                ("final", True)])
        self.assertEqual(dict(reasons), {"repeat_tool_call": 1, "tool_error": 1, "budget_exceeded": 1})
        self.assertEqual(len(msgs), 2 + 6 * 2 + 1)  # masked turns stay in context with their tool results

    def test_trace_metrics_counts_compaction_drop(self):
        m = trace_metrics(TRACE)
        self.assertEqual(m["llm_calls_trace"], 7)
        self.assertEqual(m["compactions"], 1)  # 14000 -> 6000
        self.assertEqual(m["max_prompt_tokens"], 14000)

    def test_select_keeps_all_resolved_tasks_cap_fewest_calls_first_grouped_by_repo(self):
        def run(task, bundle, calls, resolved=True):
            return {"task": task, "bundle": bundle, "resolved": resolved, "llm_calls": calls, "trace": "t",
                    "total_tokens": calls * 10, "repo": None}
        runs = [run("zeta_1", "v5l-a", 30), run("zeta_1", "v5l-b", 12), run("alpha_2", "v5l-b", 33),
                run("alpha_3", "v5l-a", 9, resolved=False), run("fastapi_14482", "v5l-a", 5)]
        kept, skipped = select(runs, 2, banned={"fastapi_14482"})
        self.assertEqual([(r["task"], r["bundle"], r["rank_in_task"]) for r in kept],
                         [("alpha_2", "v5l-b", 0), ("zeta_1", "v5l-b", 0), ("zeta_1", "v5l-a", 1)])
        self.assertEqual(skipped["reserved/held-out task"], 1)
        kept1, skipped1 = select(runs, 1, banned=set())
        self.assertEqual(skipped1["over per-task cap"], 1)
        self.assertEqual([r["bundle"] for r in kept1 if r["task"] == "zeta_1"], ["v5l-b"])

    def test_val_split_is_by_task_one_per_repo_and_deterministic(self):
        tasks = [f"repo{i % 7}_{i}" for i in range(60)]
        v = val_tasks(tasks, 0.1)
        self.assertEqual(len(v), 6)
        self.assertEqual(len({t.rsplit("_", 1)[0] for t in v}), 6)
        self.assertEqual(v, val_tasks(list(reversed(tasks)), 0.1))

    def test_local_trace_maps_notebook_path(self):
        p = local_trace("D:/gen", "/content/working/generation/groups/x_1/results/v5l-b/traces/trace_x_1.json")
        self.assertEqual(p.as_posix(), "D:/gen/groups/x_1/results/v5l-b/traces/trace_x_1.json")


class BundleSettingsTests(unittest.TestCase):
    """--bundle (2026-10-20): v2 generation traces need v2's served prompt and tools, without a SkillToolset."""

    def test_v2_has_no_skills_and_its_own_tools(self):
        from build_rft_set import ROOT, bundle_settings
        prompt, skills, minutes, tools = bundle_settings(ROOT / "submissions/ext-budgetaware-v2")
        self.assertFalse(skills)
        self.assertEqual(minutes, 8)
        self.assertEqual(tools.name, "tools_ext-budgetaware-v2.json")
        self.assertTrue(tools.is_file())
        names = [t["function"]["name"] for t in json.loads(tools.read_text(encoding="utf-8"))]
        self.assertEqual(names[:6], ["run_command", "read_file", "edit_file", "write_file", "get_status",
                                     "submit_patch"])
        self.assertTrue(prompt.startswith("You are an autonomous software engineer."))
        system = served_system(prompt, None)
        self.assertEqual(system, 'You are an agent. Your internal name is "swe_agent".\n\n' + prompt)

    def test_v5l_default_unchanged(self):
        from build_rft_set import BUNDLE_PROMPT, TOOLS, bundle_settings
        prompt, skills, minutes, tools = bundle_settings(BUNDLE_PROMPT.parents[1])
        self.assertTrue(skills)
        self.assertEqual(minutes, 8)
        self.assertEqual(tools, TOOLS)
        self.assertEqual(prompt, BUNDLE_PROMPT.read_text(encoding="utf-8"))

    def test_minutes_parameter(self):
        msgs = build_messages(TRACE, "SYS", 6)
        self.assertIn("Time allowance: 6 minutes", msgs[1]["content"])

    def test_adk_error_premature_submit_and_trailing_budget_are_masked(self):
        trace = {"steps": [
            {"step_id": 1, "source": "system", "message": "SYS"},
            {"step_id": 2, "source": "user", "message": "Fix it.\n- Time allowance: 8 minutes"},
            agent(3, "edit_file", {"filepath": "a.py"},
                  '{"error": "Invoking `edit_file()` failed as the following mandatory input parameters are not present:\\nold_string"}'),
            agent(4, "submit_patch", {}, '{"status": "ok", "patch_size": 10}'),
            agent(5, "run_command", {"command": "pytest -q"}, '{"status": "ok", "stdout": "1 passed"}'),
            agent(6, "submit_patch", {}, '{"status": "ok", "patch_size": 10}'),
            agent(7, "edit_file", {"filepath": "a.py", "old_string": "x", "new_string": "y"},
                  '{"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (28 calls)"}'),
        ]}
        msgs = build_messages(trace, "SYS")
        flags, reasons = train_flags(msgs)
        asst = [(m["tool_calls"][0]["function"]["name"], f) for m, f in zip(msgs, flags) if m["role"] == "assistant"]
        self.assertEqual(asst, [("edit_file", False), ("submit_patch", False), ("run_command", True),
                                ("submit_patch", True), ("edit_file", False)])
        self.assertEqual(dict(reasons), {"tool_error": 1, "premature_submit": 1, "budget_exceeded": 1})


if __name__ == "__main__":
    unittest.main()
