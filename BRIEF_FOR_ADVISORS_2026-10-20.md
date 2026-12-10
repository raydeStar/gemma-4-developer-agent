# Advisor brief: Kaggle "Google – The Gemma 4 Developer Agent" (state 2026-10-20)

We want ideas that beat a strong public baseline by **3+ tasks out of 54**. Please read the constraints and the
list of what already failed before suggesting anything.

## Setup and hard constraints
- **Submission:** a zip with an ADK `agent.yaml` (single agent or sub-agents), prompts, `configs/sampling.yaml`,
  `eval_config.yaml` (max_tool_calls, max_time_minutes, timeout_seconds, max_turns), optional skills (Python
  scripts the agent runs in its sandbox) and optional LoRA adapters.
- **Model:** fixed `gemma-4-31b-it-qat-w4a16-ct`, served by vLLM 0.19.1 on 4×L4 (TP=4, 32K context). 12B, E4B and
  E2B are also allowed, but 12B was worse for us.
- **Scorer:**
  - about 120 hidden SWE-style tasks from private Python repos, run **one at a time**;
  - a **hard 12 h wall for everything**, otherwise the whole submission errors;
  - patch validation is outside the 12 h;
  - public LB is 58 tasks (1 task ≈ 0.017), and the private split of about 62 tasks decides.
- **Tools:** run_command, read_file, edit_file, write_file, get_status, submit_patch, plus 3 graph tools that are
  useless.
- **Limits of the harness:**
  - no custom tools;
  - callbacks parse but **never run** on the scorer;
  - no per-agent call budgets;
  - nothing runs before the model's first turn;
  - ADK context compaction at about 14K tokens keeps only text, so tool results are lost;
  - thoughts are carried between tool calls.
- **Timing:** the per-task cap (8 min) binds on about 25–30% of hidden tasks. The best bundle uses about 11.9 of
  the 12 h, so **the time budget is saturated**: anything slower times out the whole run.

## Baseline to beat
"Budget-Aware Coding Agent v2" by Igor Zharov: public LB **0.22**, Apache 2.0. Single agent, 28 calls, 8 min,
240 s, temperature 0.2, thinking 4096, a disciplined prompt that requires an edit by call 12 and allows 2 verify
calls.
- The LB top is 0.24, one task above v2. About 27 teams sit at 0.22.
- Our scorer-pressure bench reproduces v2's hosted score. On 54 held-out public-repo tasks, v2 scored
  **11, 14, 14 and 12** across 4 runs. Run-to-run noise is about ±2–3 tasks.

## What we found about v2's failures
- **54% of its failures never make an edit** before hitting the time or call limit.
- It finds the right file early, then spends about 20 calls reading in slices or prototyping.
- Within tasks it solves only sometimes: if it edits by call 12 it solves 69%, otherwise 40%.
- Wrong fixes are rare. 20% of failures re-read files after compaction.

## Already tested on top of v2 (all flat or worse; paired full54 at scorer pressure)
| Idea | Result |
|---|---|
| Prompt rules: no prototyping, one-call function view, 4-calls-left edit deadline | −5 over 2 runs |
| Two-phase scout → fixer (SequentialAgent, fresh context) | much worse: scout burns all 28 calls, no per-agent cap |
| Locator skill (one call greps the issue terms and prints function line ranges) | −2; used in 32/54 runs |
| 6-min cap + thinking 2048 | −5 |
| Thinking 2048 alone | −2 (20-task screen) |
| Temperature 1.0 + top_k 64 (Google's recommended settings) | tie, but 7% slower |
| Temperature 0.4 + top_k 64 | −3 |
| 12B model | much worse |
| One-line notes with each tool call, to survive compaction | −4 (20-task screen) |
| LoRA rejection-sampling fine-tune (on an older bundle) | 12 vs 11, but per-call slowdown means more cap hits |

## In progress
LoRA RFT on v2's own successful trajectories (202 training tasks × 2 attempts), trained on the exact W4A16
weights. The earlier adapter cut calls by 11% but per-call latency rose.

## What would help
Ideas likely to produce **≥3 extra solves per 54 without using more wall time**, that respect the harness limits
above. Concrete evidence or numbers from other teams is especially welcome.
