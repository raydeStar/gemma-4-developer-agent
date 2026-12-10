# R7: How the hosted scorer spends its 12 hours, and what fits (2026-10-17)

CPU-only desk research. No inference, no uploads. Sources are the local official
wheels and README, our own bench outputs (timing fields only), and public forum
posts read on 2026-10-17. Scratch scripts were kept outside the repo.

## 1. What the scorer actually does

### Official statements

- **Overview > Evaluation**: the agent has 12 hours to submit patches for all
  tasks. Sandbox setup counts and patch validation does not. Per-task limits in
  `eval_config.yaml` are optional.
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)
- **Staff (Ryan Holbrook), thread 743063, about 23 days ago**: tasks run
  "Sequentially." The scorer reads only the four `eval_config.yaml` fields, and
  each defaults to no limit. Going over 12 h errors the whole submission.
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743063)
- **Same thread, staff, about 10 days ago**: the planned "score unfinished tasks
  as 0" fix is being reconsidered. Public and private tasks run in the **same**
  12-hour evaluation. Treat whole-submission failure as current behaviour.
- **Staff, thread 743964**: "we don't support parallel calls". The answer to the
  12 h overrun fix was "Not yet. Budget per task using eval_config.yaml."
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743964)
- **Staff, thread 743663**: validation takes about two hours if every task gets
  a patch. A no-patch submission takes about ten minutes.
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743663)
  So per-task sandbox setup is seconds, not minutes, and validation is a
  separate stage after the 12 h generation stage.
- **Staff, pinned thread 747519 ("Kaggle Error" & queue delays)**: queue time is
  separate from run time. The queue was about 33 h, later about 14 h. Kaggle
  doubled its L4 machines and added a one-pending-submission limit.
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519)

### Contestant reports (useful, but not official)

- **Thread 748618**: the same 50-call/15-min bundle completed on 10-05 and
  exceeded the runtime on 10-08 and 10-10. Another participant says
  "8 mins + 28 calls timed out", which is our v5l configuration.
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748618)
- **Thread 747857 (Ayush Thakur)**:
  - Kaggle 4xL4 with one agent at a time is about 1.25x slower per token than
    their single-agent B40 setup.
  - A **5.5-min / 50-call** submission completed on Kaggle.
  - Command timeouts almost never bind (0.06-0.47% of commands).
  (https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747857)
- **Thread 743063 (Varun Ambadi)**: two runs that went past 12 h still scored,
  and a later one errored. The enforcement point is not perfectly
  deterministic, or the recorded duration includes something else.

### Code paths (local copies of the official packages)

- **vLLM server** (`adk_submission 0.2.13 server.py`, `VllmServer.build_cmd`):
  - The scorer is configured with TP=4, `gpu_memory_utilization` 0.80,
    `max_model_len` 32768 and the gemma4 parsers (`HARNESS_README.md` section 3.1).
  - It never passes `--max-num-seqs`. Our Kaggle traces also show vLLM's
    default prefix caching active (about 90% of prompt tokens cached).
  - `--enable-lora` is only added when adapters are mounted.
- **Task scheduling** (`swegemma 0.2.11 evaluate.py`): a single queue. If
  `concurrency == 1`, tasks run one at a time in a plain `for` loop. Hosted runs
  are sequential, so only one LLM request is ever in flight.
  - **Participants cannot change concurrency.** `eval_config.yaml` has no such
    field, and ParallelAgent fan-out is unsupported per staff.
- **Per-task limit** (`harness/agent_runner.py`): `asyncio.timeout(max_time_minutes*60)`
  wraps only the agent loop.
  - The timer starts at `start_agent_session()`, after container start, wheel
    setup and snapshot extraction (README section 7.1).
  - At the limit, the in-flight LLM call is cancelled and the harness captures
    the working-tree diff as a fallback patch (`git add -N . && git diff`). The
    task is still scored.
  - One task's worst-case cost is the cap plus about 10-20 s of setup and
    teardown.
- **Shell commands** (`timeout_seconds`): each command is limited to
  `min(timeout_seconds, remaining agent time)`. A command that times out returns
  an error and does not end the session.
- **Verification** (`verify_task`, Container B, pytest with `-o timeout=0`)
  happens after the agent phase. On the hosted scorer it is outside the 12 h,
  per the overview and the 743663 answer.

**Net:** hosted wall ≈ server startup + Σ over all N tasks of (sandbox setup +
min(agent time, cap)). N covers public and private tasks together.

## 2. Timing model and calibration

### Per-task cost driver

We fitted per-task wall time on the Kaggle 4xL4 sequential benches. These used
the exact hosted engine and public competition tasks: `eval/kaggle-bench/20261008-*`,
198 task-runs, 80 of them budget-fit.

```
wall_s ≈ 10.7 + 0.0339 * completion_tokens + 0.19 * llm_calls     (R² = 0.935)
```

- Decode tokens explain almost all the time, at about 29.5 effective tokens/s.
- The 11 s intercept covers setup, verification and tools. It agrees with
  staff's ten-minute no-patch run.
- Tool execution and in-episode test runs are second-order.
- Budget-fit averages 7.3k completion tokens and 24.7 LLM calls per task, and
  takes 4.28 min/task wall on Kaggle-sequential (4.10 min agent-only).

### Hosted model

```
hosted_h = (8 min startup + N * mean_i[ min(k * A_i, cap) + 0.18 min ]) / 60
```

- `A_i` is the Kaggle-sequential agent minutes for task i, using budget-fit's
  80 measured task-runs.
- `k` is the hosted slowdown relative to our public-task Kaggle bench. It
  covers different private repos, possible scorer drift, and anything else we
  have not measured.

### Fitting k to the four hosted outcomes

All four bundles used 8 min / 240 s commands.

| bundle | relative cost vs budget-fit | hosted |
|---|---|---|
| budget-fit 28/8 | 1.00 | finished 0.15 (10-08) |
| bf-verifyskill4 36/8 | ~1.00-1.07 (Kaggle conc-2 runs 15-17) | timeout |
| v5l 28/8 | 1.06 (Colab 3.93 vs 3.71; Kaggle L4 5.56 vs 5.20) | timeout |
| v5c 36/8 | ~1.39 (Colab 5.17 vs 3.71) | timeout |

- **N = 129:** k ∈ [1.39, 1.42]. Kaggle L4 itself measured 1.40x Colab, so this
  N fits our own hardware ratio almost exactly.
- **N = 120:** k ∈ [1.58, 1.62].

### Predicted hosted wall (at mid k)

| bundle | N=120 | N=129 |
|---|---|---|
| budget-fit (8 min cap) | 11.91 h | 11.88-11.90 h |
| v5l | 12.27 h | 12.30 h |
| v5c | 13.9 h | 14.1 h |

### What the model implies

- **Budget-fit's safety margin is about 1%.** Task-sampling noise alone
  (bootstrap SD 0.4 h) gives it a **~40% chance of timing out on any rerun**.
  The pending exact re-upload (57312769) is close to a coin flip under this
  model. It is not a clean "scorer slowed down" test: a timeout fits both
  "slower scorer" and "budget-fit was always marginal".
- The 8-min cap binds on about 24-32% of hidden tasks. That is why a 6% slower
  bundle tips over: capped tasks cannot grow, so all the extra time lands on the
  uncapped ones.

### Uncertainty

- There are n=4 hosted outcomes (1 finished, 3 timed out). Together they only
  bracket k; they do not measure it.
- N is unknown (120-129).
- A_i comes from public repos.
- Contestants report the same bundle finishing one day and timing out another,
  so k probably drifts from run to run by several percent.
- Bundle ratios come from different machines and task sets (heldout full54, or
  Kaggle conc-2), each with about ±5% noise.

## 3. Levers: hosted wall saved per solve put at risk

Budget-fit's measured tasks (Kaggle-sequential n=80 with 24 resolved; Colab
full54 n=54 with 16 resolved). A hosted cap T acts like a Kaggle-bench cap of
T/k ≈ T/1.41. "At risk" means a resolved task ran past the cut. Some of these
would still pass through the fallback diff.

| lever (hosted setting) | hosted wall change (N=129) | solves at risk |
|---|---|---|
| max_time 8 → 7 | 11.9 → 11.3 h | ~1/24 (4%) |
| max_time 8 → 6 | → 10.5 h | ~2-3/24 (8-12%) |
| max_time 8 → 5.5 | → 10.1 h | ~3/24 |
| max_time 8 → 5 | → 9.6 h, **and completion guaranteed for N ≤ ~135 whatever the speed** | ~4-5/24 (~20%) |
| max_tool_calls 28 → 24 | about -7% | 5/24 (21%) |
| max_tool_calls 28 → 22 | about -11% | 6/24 |
| thinking_budget 4096 → 2048 | at most -6% (only 6.4% of completion tokens fall above 2048 per call) | unknown; v5l already uses 2048 and was not faster |
| thinking_budget → 1024 | at most -17% if the model does not compensate | unknown, likely real |
| timeout_seconds / in-episode tests | <1-2% (tools are second-order; command timeouts almost never fire) | ~0 |
| concurrency / vLLM knobs | not participant-controllable | n/a |

### Top 3 levers

1. **`max_time_minutes`.** It is the only hard bound, and it cuts the slow tail
   that rarely resolves. It has the best saving per solve lost and can be made
   an absolute guarantee: `N_max = (720 - 8) / (cap + 0.3)`.
2. **Completion tokens per task** (prompt brevity, thinking budget, fewer
   long-thinking calls). Time is about 0.034 s per completion token. Every 10%
   fewer tokens is about 10% less uncapped time, and the solve cost depends on
   the bundle. Measure tokens per task, not just calls.
3. **`max_tool_calls`.** It saves real time but costs more solves per hour
   saved, because resolved tasks often use 21-28 calls. Keep 28 rather than
   cutting it.

## 4. A "safe" bundle budget

**Target:** predicted hosted wall ≤ 10.5 h at the pessimistic (N=129, k=1.42)
point. That is ≥12.5% margin, about 3-4 sampling SDs, with room for some k drift.

- **Recommended:** `max_time_minutes: 6`, `max_tool_calls: 28`, `max_turns: 80`,
  `timeout_seconds: 240`, `thinking_budget` ≤ 2048, `max_output_tokens` 4096-8192.
  - Budget-fit-like behaviour → about 10.5 h. P(timeout) ≈ 0 from sampling
    noise, but it is **not** robust to a >15% scorer slowdown.
  - Mean completion tokens per task ≤ about 7k, the budget-fit level.
- **Belt-and-braces:** `max_time_minutes: 5`. It cannot time out for N ≤ about
  135 at any scorer speed, and puts roughly 15-20% of budget-fit's solves at risk.
- **Bench gate for a new candidate:**
  - mean Kaggle-sequential wall ≤ 3.5 min/task under the chosen hosted cap
    (budget-fit is 4.28 under 8 min); or
  - Colab full54 conc-2 mean ≤ about 3.3 min/task.
  - Read either gate with the cap applied, not as an uncapped average.
- **Do not** read budget-fit's single finish as a safe ceiling. Under this model
  it is sitting on the line.

## 5. Open items

- Result of 57312769, the exact budget-fit re-upload. Under this model either
  outcome is fairly likely, so do not over-read it.
- The hidden N (still 120-129) and whether the hosted scorer uses Docker or the
  subprocess sandbox. Both only move the 0.18-min per-task overhead.
- Whether a 6-min cap costs fewer solves on hosted than the "at risk" counts
  suggest. The prompt states the time allowance, so the agent may adapt.
