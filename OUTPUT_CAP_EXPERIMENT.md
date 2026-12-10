# First reliability experiment: response cap

Declared before changing the candidate agent, 25 September 2026. Primary lane: harness capability and time efficiency. The preceding one task smoke is the historical control, not an interleaved or repeated comparison.

## Observation and hypothesis

On `rich_3894`, the unchanged neutral agent edited the right file by about 28 seconds. Its reproduction command returned 5,000 stdout characters and hid its success marker. The subsequent model response spent 16,384 output tokens and about 130.74 seconds repeating `...` until the official harness nudged it into submitting. The clean verifier passed 42 tests, with four skipped.

Hypothesis: reducing only `generate_content_config.max_output_tokens` from 16,384 to **2,048** will cap this particular runaway response early enough for the existing continuation nudge to recover submission within the same four minute task budget. The smaller cap could also interrupt productive reasoning or tool calls. A pass on one previously inspected task is diagnostic, not a general performance gain.

## Frozen comparison

- Control: `submissions/e0-neutral/agent.yaml`, SHA-256 `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`; saved result `runs/gguf-smoke-20260925T182020781393Z/` (resolved, 173.12 seconds, 18,880 completion tokens, 11 completed model calls, eight budgeted tools, 42 passed/four skipped). No new control call is scheduled in this bounded development check.
- Candidate: `submissions/e1-output-cap/agent.yaml`, SHA-256 `71c52f814f4dd27b878d13b2ff28a244e92719e832357ba84302f1fe0efc0abd`, with the same YAML except `max_output_tokens: 2048`. No prompt, tool, thinking flag, sampling, budget, model or runtime edit is part of this candidate.
- Task: exactly `rich_3894` from the same `tasks.jsonl` SHA-256 `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`. This task is already inspected; no holdout claim.
- Runtime: the previous 31B Google QAT Q4_0 GGUF plus matching QAT assistant, llama.cpp b11146 MTP3, 32K context, F16 KV, and its prior hashes/profile. Same inherited local min-p 0.05. The sandbox image remains `sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6`.
- CLI: four minute task cap, 60 tool calls, 40 turns, 60 second shell commands, concurrency one. Windows owner startup 120 seconds and server watchdog 900 seconds; Linux CLI watchdog 450 seconds. Two authenticated WSL endpoint envelopes before the task. One candidate attempt, no automatic retry.

## Gate and stopping rule

Record clean verifier result, patch and explicit submission, task duration, model calls, completion and cached tokens, longest single model response, continuation nudges, tool failures, sampled whole GPU peak, and exact resource cleanup. The candidate passes this **development diagnostic** only if it resolves the task with 42 passing tests and four skipped, submits explicitly, completes within 120 seconds, uses at most 8,000 completion tokens, and has no response over 2,048 completion tokens. Compare patch content and trace to the historical control. A failed cap/compile/tool/verification check rejects the candidate for this task. A passing check merely warrants a fresh paired repeat and a disjoint public task before promotion; neither is authorized by this bounded run alone.

Preserve all receipts, including failures. Do not edit official harness/evaluator or inspect reference patches to tune behavior. Do not submit to Kaggle, train, or start a task sweep. Revert the candidate from any future selected submission if this gate fails; keep its experiment artifact for audit.

## Outcome

**Development diagnostic passed; mechanism remains inconclusive.** The single candidate run is `runs/gguf-output-cap-20260925T183540969763Z/`. The official CLI completed `rich_3894` with `resolved=true`, clean verifier exit 0, **42 passed and four skipped**, and an explicit final patch submission. It took **60.89 seconds** under the unchanged four minute task cap. No second task or automatic retry was run.

| Saved measure | Historical 16,384 cap | Candidate 2,048 cap |
|---|---:|---:|
| Task duration | 173.12 s | **60.89 s** |
| Completion tokens | 18,880 | **3,469** |
| Longest completed response | 16,384 tokens | **1,708 tokens** |
| Completed model calls | 11 | 15 |
| Budget charged tool calls | 8 | 12 |
| Continuation nudges | 1 | **0** |
| Final patch | 1,125 bytes, two files | **797 bytes, one file** |
| Clean verifier | 42 passed, four skipped | 42 passed, four skipped |

The candidate reproduced the issue, edited `rich/_inspect.py`, reran its reproduction, and ran `pytest tests/test_inspect.py` itself: **41 passed, four skipped** in that focused test. It initially submitted a two-file patch that included its temporary `repro.py`, noticed the extra file, removed it, and explicitly submitted again. The final submitted patch contains only the eight-line change in `rich/_inspect.py`; the independent verifier then passed. Its extra calls and tools were productive, but this single trace does not establish average cost or general reliability.

The observed task duration is 112.23 seconds shorter and the completion-token count is 15,411 lower than the saved control. Those differences are **descriptive, not causal**: the runs were neither paired nor repeated, the agent took a different path, and no candidate response actually reached 2,048 tokens or triggered a continuation nudge. The experiment therefore did **not** observe the cap interrupting a loop. We cannot say the cap fixed the failure, or promote it as a demonstrated agent improvement. The prior backend min-p 0.05 and MTP numerical-equivalence limits also remain.

The candidate trace totals 135,429 cumulative prompt tokens, 124,378 cached prompt tokens, and 3,469 completion tokens across 15 model calls. These cumulative counts are not a simultaneous context length or all newly processed tokens. The sampled whole-GPU peak was 23,083 MiB, including desktop use. Full Windows run time was 81.938 seconds, including 8.563 seconds startup, WSL envelope probes, official task, and cleanup. The server, WSL helper and port 8001 stopped; the temporary image alias was removed and the original image and unrelated container were preserved. The server exit code 1 reflects deliberate Windows termination after successful work.

The candidate remains a separate, inspectable development artifact. A later promotion decision requires a newly declared paired comparison and a disjoint public task. A replay of the saved pre-loop model input at both caps could test the narrower interruption mechanism; it would still not prove task-level gain. The next user-directed load can decide whether to spend that GPU time. No further inference was started here.
