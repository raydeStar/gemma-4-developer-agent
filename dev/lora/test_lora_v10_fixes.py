"""CPU unit tests for the v10 LoRA pipeline fixes (extract_trajectories, sanitize_sft, validate_sft, export_onpolicy_examples, render_sft)."""
import json
import unittest

from extract_trajectories import to_messages
from export_onpolicy_examples import classify_attempt_examples
from sanitize_sft import load_schemas, sanitize
from validate_sft import check, schemas as val_schemas


class LoraV10FixesTests(unittest.TestCase):
    def setUp(self):
        self.schemas = load_schemas()
        self.val_schemas = val_schemas()

    def test_extract_trajectories_merges_final_thinking_and_text_into_single_assistant_turn(self):
        trace = {
            "steps": [
                {"source": "system", "message": "SYS"},
                {"source": "user", "message": "Time allowance: 3.2 minutes\nFix bug."},
                {
                    "source": "agent",
                    "message": "Let me submit.",
                    "tool_calls": [{"tool_call_id": "c1", "function_name": "submit_patch", "arguments": {}}],
                    "observation": {"content": '{"status": "success"}'},
                    "metrics": {"prompt_tokens": 100, "completion_tokens": 25},
                },
                {
                    "source": "agent",
                    "message": "The patch is submitted; now summarize the fix.",
                    "tool_calls": None,
                    "extra": {"event_type": "thinking"},
                },
                {
                    "source": "agent",
                    "message": "Fixed the issue in utils.py.",
                    "tool_calls": None,
                    "extra": {"event_type": "final"},
                    "metrics": {"prompt_tokens": 150, "completion_tokens": 40},
                },
            ]
        }
        msgs, final_ctx = to_messages(trace)
        self.assertEqual(final_ctx, 190)
        roles = [m["role"] for m in msgs]
        self.assertEqual(roles, ["system", "user", "assistant", "tool", "assistant"])
        self.assertEqual(msgs[-1]["reasoning_content"], "The patch is submitted; now summarize the fix.")
        self.assertEqual(msgs[-1]["content"], "Fixed the issue in utils.py.")
        self.assertEqual(msgs[-1]["completion_tokens"], 40)

    def test_sanitize_heals_split_final_turn_and_masks_errors_repeats_thoughtless_and_overbudget(self):
        ex = {
            "task": "astropy_12907",
            "run": "local-1",
            "messages": [
                {"role": "system", "content": "SYS"},
                {"role": "user", "content": "Fix bug."},
                # 1. Invalid tool call -> folded, should NOT stitch reasoning onto step 2 because step 2 has its own reasoning
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "DROPPED_INVALID_REASONING",
                    "tool_calls": [{"id": "c_bad", "type": "function", "function": {"name": "nonexistent_tool", "arguments": "{}"}}],
                },
                {"role": "tool", "tool_call_id": "c_bad", "content": '{"status": "error"}'},
                # 2. Failed run_command -> kept in context with train=False
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "Run grep to locate symbol.",
                    "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": '{"command": "grep -rn foo src/"}'}}],
                },
                {"role": "tool", "tool_call_id": "c1", "content": '{"status": "error", "returncode": 1}'},
                # 3. Clean read_file -> train=True
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "Read the target file.",
                    "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "read_file", "arguments": '{"filepath": "src/a.py"}'}}],
                },
                {"role": "tool", "tool_call_id": "c2", "content": '{"status": "success", "content": "x = 1\\n"}'},
                # 4. Consecutive identical read_file -> train=False
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "Read the target file again.",
                    "tool_calls": [{"id": "c3", "type": "function", "function": {"name": "read_file", "arguments": '{"filepath": "src/a.py"}'}}],
                },
                {"role": "tool", "tool_call_id": "c3", "content": '{"status": "success", "content": "x = 1\\n"}'},
                # 5. Thoughtless tool call (e.g. from public trace) -> train=False
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "",
                    "tool_calls": [{"id": "c4", "type": "function", "function": {"name": "get_status", "arguments": "{}"}}],
                },
                {"role": "tool", "tool_call_id": "c4", "content": '{"status": "success"}'},
                # 6. Over-budget step (>2048 completion tokens) -> train=False
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "Thinking deeply about the edit.",
                    "completion_tokens": 2500,
                    "tool_calls": [{"id": "c5", "type": "function", "function": {"name": "edit_file", "arguments": '{"filepath": "src/a.py", "old_string": "x = 1", "new_string": "x = 2"}'}}],
                },
                {"role": "tool", "tool_call_id": "c5", "content": '{"status": "success"}'},
                # 7. Clean submit_patch -> train=True
                {
                    "role": "assistant",
                    "content": "",
                    "reasoning_content": "Changes verified, submitting patch.",
                    "tool_calls": [{"id": "c6", "type": "function", "function": {"name": "submit_patch", "arguments": "{}"}}],
                },
                {"role": "tool", "tool_call_id": "c6", "content": '{"status": "success"}'},
                # 8 & 9. Pre-extracted split final turn (thinking in content, followed by final text) -> merged into one!
                {"role": "assistant", "content": "Final turn thinking before summary.", "reasoning_content": ""},
                {"role": "assistant", "content": "Resolved the bug in src/a.py.", "reasoning_content": ""},
            ],
        }
        cleaned, why = sanitize(ex, self.schemas)
        self.assertIsNone(why)
        self.assertIsNotNone(cleaned)
        # Validate passes with zero errors
        errs = check(cleaned, self.val_schemas)
        self.assertEqual(errs, [])

        asst_msgs = [m for m in cleaned["messages"] if m["role"] == "assistant"]
        # Should be 6 assistant messages: c1 (masked error), c2 (clean), c3 (masked repeat), c4 (masked thoughtless),
        # c5 (masked overbudget), c6 (clean submit), final merged reply (clean) -> total 7 assistant turns
        self.assertEqual(len(asst_msgs), 7)
        # Folded invalid call reasoning must NOT be stitched onto c1
        self.assertNotIn("DROPPED_INVALID_REASONING", asst_msgs[0]["reasoning_content"])
        # Check train flags
        train_flags = [m.get("train", True) for m in asst_msgs]
        self.assertEqual(train_flags, [False, True, False, False, False, True, True])
        # Final turn merged properly
        self.assertEqual(asst_msgs[-1]["reasoning_content"], "Final turn thinking before summary.")
        self.assertEqual(asst_msgs[-1]["content"], "Resolved the bug in src/a.py.")

    def test_classify_attempt_examples_filters_bad_calls_while_keeping_recovery_context(self):
        call1_asst = {
            "role": "assistant",
            "content": "",
            "reasoning_content": "Try editing foo.py.",
            "tool_calls": [{"id": "tc1", "type": "function", "function": {"name": "edit_file", "arguments": '{"filepath": "foo.py"}'}}],
            "train": True,
        }
        call2_asst = {
            "role": "assistant",
            "content": "",
            "reasoning_content": "Read foo.py first to recover from the failed edit.",
            "tool_calls": [{"id": "tc2", "type": "function", "function": {"name": "read_file", "arguments": '{"filepath": "foo.py"}'}}],
            "train": True,
        }
        call3_asst = {
            "role": "assistant",
            "content": "",
            "reasoning_content": "Repeat the exact same read_file call.",
            "tool_calls": [{"id": "tc3", "type": "function", "function": {"name": "read_file", "arguments": '{"filepath": "foo.py"}'}}],
            "train": True,
        }
        call4_asst = {
            "role": "assistant",
            "content": "",
            "reasoning_content": "",
            "tool_calls": [{"id": "tc4", "type": "function", "function": {"name": "submit_patch", "arguments": "{}"}}],
            "train": True,
        }
        call5_asst = {
            "role": "assistant",
            "content": "Done.",
            "reasoning_content": "All set.",
            "train": True,
        }
        examples = [
            {
                "task": "t1", "run": "1", "call_index": 1,
                "messages": [{"role": "user", "content": "hi", "train": False}, call1_asst],
                "prompt_token_ids": [1, 2], "completion_token_ids": [3, 4],
            },
            {
                "task": "t1", "run": "1", "call_index": 2,
                "messages": [
                    {"role": "user", "content": "hi", "train": False},
                    dict(call1_asst, train=False),
                    {"role": "tool", "tool_call_id": "tc1", "content": '{"status": "error", "message": "old_string not found"}', "train": False},
                    call2_asst,
                ],
                "prompt_token_ids": [1, 2, 3, 4, 5, 6], "completion_token_ids": [7, 8],
            },
            {
                "task": "t1", "run": "1", "call_index": 3,
                "messages": [
                    {"role": "user", "content": "hi", "train": False},
                    {"role": "tool", "tool_call_id": "tc2", "content": '{"status": "success"}', "train": False},
                    call3_asst,
                ],
                "prompt_token_ids": [1, 2, 7, 8, 9], "completion_token_ids": [10, 11],
            },
            {
                "task": "t1", "run": "1", "call_index": 4,
                "messages": [
                    {"role": "user", "content": "hi", "train": False},
                    {"role": "tool", "tool_call_id": "tc3", "content": '{"status": "success"}', "train": False},
                    call4_asst,
                ],
                "prompt_token_ids": [1, 2, 10, 11, 12], "completion_token_ids": [13, 14],
            },
            {
                "task": "t1", "run": "1", "call_index": 5,
                "messages": [
                    {"role": "user", "content": "hi", "train": False},
                    {"role": "tool", "tool_call_id": "tc4", "content": '{"status": "success"}', "train": False},
                    call5_asst,
                ],
                "prompt_token_ids": [1, 2, 13, 14, 15], "completion_token_ids": list(range(2050)),
            },
        ]
        classified = classify_attempt_examples(examples, max_completion_tokens=2048)
        self.assertEqual(
            [(c["call_index"], c["train_target"], c["skip_reason"]) for c in classified],
            [
                (1, False, "tool_error"),
                (2, True, None),
                (3, False, "repeat_tool_call"),
                (4, False, "missing_thought"),
                (5, False, "over_max_completion_tokens"),
            ],
        )
        # Call 2 (the recovery call) still has Call 1 and its error in prompt_token_ids!
        self.assertEqual(classified[1]["prompt_token_ids"], [1, 2, 3, 4, 5, 6])

    def test_classify_reads_vllm_reasoning_and_keeps_deliberate_shell_failures(self):
        # vLLM 0.19.1's ChatMessage carries the thought as `reasoning`, not `reasoning_content`.
        def step(index, name, args, prev_tool=None):
            msgs = [{"role": "user", "content": "hi", "train": False}]
            if prev_tool:
                msgs.append({"role": "tool", "tool_call_id": f"tc{index - 1}", "content": prev_tool, "train": False})
            msgs.append({"role": "assistant", "content": "", "reasoning": f"step {index}",
                         "tool_calls": [{"id": f"tc{index}", "type": "function",
                                         "function": {"name": name, "arguments": args}}]})
            return {"task": "t", "run": "1", "call_index": index, "messages": msgs,
                    "prompt_token_ids": [index], "completion_token_ids": [index] * 3000}
        failing_repro = '{"status": "error", "exit_code": 1, "output": "AssertionError: bug reproduced"}'
        bad_args = '{"status": "error", "message": "INVALID_ARGUMENTS: missing required argument command"}'
        examples = [step(1, "run_command", '{"command": "python /tmp/repro.py"}'),
                    step(2, "run_command", '{"cmd": "ls"}', prev_tool=failing_repro),
                    step(3, "read_file", '{"filepath": "a.py"}', prev_tool=bad_args),
                    step(4, "submit_patch", "{}")]
        got = [(c["call_index"], c["skip_reason"]) for c in classify_attempt_examples(examples)]
        self.assertEqual(got, [(1, None), (2, "tool_error"), (3, None), (4, None)])
        capped = classify_attempt_examples(examples, max_completion_tokens=2048)
        self.assertEqual(capped[0]["skip_reason"], "over_max_completion_tokens")


if __name__ == "__main__":
    unittest.main()
