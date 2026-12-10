# Advisor brief: Kaggle "Google – The Gemma 4 Developer Agent" (state 2026-10-21)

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
  **11, 14, 14, 12, 8 and 12** across 6 runs. Run-to-run noise is about ±2–3 tasks.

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
| LoRA fine-tune on v2's own 303 successful trajectories (W4A16 base, r32, 2 epochs) | −5 over 2 runs (15 vs 20): 12% fewer calls, but slower calls, so 82 vs 66 cap timeouts |
| Conditional "prove it with a test" rule (32 calls) | 9 vs 13 |

## Time audit of v2 (8 full runs, 378 traced task runs)
- 98% of wall time is model calls, and about 82% of that is token generation (~26 ms/token). Tool execution is 1.4%.
- Thinking per call: p50 ~100 tokens, p90 ~650. The 4096 thinking cap is rarely reached, so cutting the budget
  saves at most ~2–3%.
- **No cap-timeout run was a near miss:** none was ever solved, and only 13 of 167 had edited a file that solved runs
  edited. Speed alone is worth at most ~1–2 tasks per 54.
- The 28-call cap binds about as often as the clock (a third of solved runs use all 28 calls).
- 32% of edit_file calls lose old_string. The model closes new_string with a backtick instead of the string
  delimiter, and the vLLM gemma4 parser silently swallows the next argument. It is triggered by `
`/backslash-escaped
  values. It costs time (~3.6%) but no measurable solves, because the model falls back to a Python heredoc edit.
- Calls made after the 28-call budget is spent cost ~4.9% of wall and cannot change the graded tree.

## In progress
"v2-tidy": three prompt lines (stop after call 28; edit-argument formatting; no edit_file retry after a missing
old_string). It aims for 3–6% less wall time as headroom on the 12 h wall, not as a score gain.

## Our read
v2 looks close to the ceiling of this model under these limits. Every smarter-but-slower idea has lost, and there
is no hidden speed lever. The edge has to come from something qualitatively different.

## What would help
- Ideas likely to produce **≥3 extra solves per 54 without using more wall time**, that respect the harness limits
  above.
- Most useful: what the 0.24 teams or other strong teams actually changed (forum posts, notebooks, write-ups).
  Also: anything that changes *which* tasks get solved rather than how fast, such as different issue-reading or
  localisation strategies, or smarter use of the 28 calls.
- Please skip: prompt rules that add calls or verification steps, more thinking, sub-agent pipelines, temperature
  changes and LoRA. We have tested all of these.
