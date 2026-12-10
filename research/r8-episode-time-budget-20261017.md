# R8: where episode wall time goes, and how to get a faster budget-fit (2026-10-17)

CPU-only trace analysis. No inference, no uploads. Hidden tests, gold patches and
`fastapi_14482` were not opened. Only agent traces, run summaries and pass/fail flags were used.
Scripts and the per-call extract are in the session scratchpad (`extract.py`, `a1.py` to `a4.py`,
`calls.jsonl`). They are not kept in the repo.

## Data actually available

| Source | Bundle(s) | n | Per-call traces? | Notes |
|---|---|---|---|---|
| `eval/dev-loop/full54-v5l-vs-budgetfit-20261016` | ext-budgetfit-v5, v5l-bflimits | 54+54 | **No.** The return has only `summary.json` (wall, call counts, resolved, shared vLLM counters) | Colab A100-80, concurrency 2, ts 1.0. This is the time anchor: budget-fit 16/54 at 3.71 min, v5l 16/54 at 3.93 min |
| `eval/dev-loop/20261014-morning/full54-v5d-return-v27` | v5c, v5d | 54+54 | yes | Colab parity. Limits 36 calls / 8 min, thinking 2048 |
| `eval/dev-loop/full54-v5e-vs-v5d-20261015` | v5d, v5e | 54+54 | yes | same |
| `eval/lora-rft-20261016/gen-b/.../generation` | v5l-b (28/8, thinking 2048) | 202 | yes | A100-40, 6 streams, ts 1.6. Decode is ~1.95x slower than parity (ITL 42 vs 22 ms) |
| `eval/kaggle-bench/20261008-1*-bench{4,5}*` | ext-budgetfit-v5 | 48 | yes | vLLM. The only budget-fit traces on the real engine. Different tasks |
| `eval/dev-loop/20261013-1342-...-budgetfit-calibration` | ext-budgetfit-v5 | 54 | yes | llama.cpp GGUF. Same 54 tasks, so it is used for call-index behaviour only. Its timing and edit-failure rates are engine artefacts |

Every trace step carries prompt and completion tokens plus the agent-elapsed time of the LLM response.
Every tool observation carries its own elapsed time, so tool execution time is measured directly.
LLM time is the gap from the previous tool result to the next response.

## 1. Time decomposition per episode (Colab parity)

Measured on the v5 traces (216 runs). The fitted per-call LLM time is `21.7 ms × completion tokens` plus a small
remainder. That 21.7 ms matches vLLM's own inter-token latency of 22.2 ms.

| Component | v5c/v5d/v5e (≈300 s/task) | budget-fit anchor, estimated (223 s/task) |
|---|---|---|
| **Decode** (completion tokens, thinking included) | **186–197 s (62–65%)** | ~160 s (~71%): 7.2k tok × 22 ms (Kaggle bf traces) |
| **Hidden compaction summariser calls** | **~41 s (14%)**: 2.04 per task × ~20 s each | ~30 s (~13%): ~1.5 per task |
| Prefill (vLLM-measured 0.58 s per request, 89% prefix-cache hits) | ~18 s (6%) | ~15 s (7%) |
| First call (system prompt + task) | 3–5 s | 3–5 s |
| Tool execution | 31–37 s (11%), of which the **diffcheck skill is 23–34 s** | ~3–5 s (no skills; pytest and python calls take <1 s) |
| Setup + final evaluation + harness | 15–19 s (5–6%) | ~15 s |

**Decode dominates.** Next come compactions. They are invisible in the trace and show up as a 20 s jump on the
step after the prompt drops (36 s in gen-b). The ADK `EventsCompactionConfig` fires at a 14,336-token
prompt. That setting belongs to the scoring path, but the bundle controls how fast the prompt grows.

- Tool time is negligible for budget-fit.
- The v5l vs budget-fit gap (+13 s/task) is roughly the diffcheck skill's tool time (~20 s/task, 2.3 calls).
  Thinking 2048 vs 4096 saved part of that back.
- Pytest/test runs are not a time sink: 0.5 per task, under 0.5 s each.
- "Failures use 74% of wall" is mostly arithmetic. In the anchor, failed budget-fit runs average 226 s against 214 s for
  solved runs; they are simply 38 of the 54 tasks. Any saving therefore has to cut per-call cost or calls on
  every run.

## 2. Thinking tokens

Thinking was not logged separately. The traces store the thought text as the step message.
"Non-argument tokens" are completion minus tool-argument tokens (args chars/3), which is about thinking plus a short visible text.
These make up 73–77% of all completion tokens.

| Set (thinking budget) | non-arg tokens/call p50 / p90 / p99 / max | share of decode cut at 512 / 1024 / 1536 / 2048 |
|---|---|---|
| v5c/v5d/v5e (2048) | 60 / 590 / 2060 / 2160 | 24% / 11% / 4.5% / 0.5% |
| gen-b v5l-b (2048) | 61 / 651 / 2043 / 4096* | 25% / 11.5% / 4.5% / 0.6% |
| budget-fit Kaggle vLLM (4096) | 70 / 641 / 2485 / 4113 | 28% / 14% / 8% / 5% |
| budget-fit GGUF calib (4096) | 63 / 504 / 3171 / 8192 | 28% / 17% / 11% / 7% |

\*4096 = `max_output_tokens`. A few calls (3–4 per 54 tasks) run to the output cap.

- **vLLM enforces the budget.** At 2048, p99 sits at 2043–2062. The knob is
  `configs/sampling.yaml: thinking_config.thinking_budget`. adk-submission passes it to vLLM as
  `extra_body.thinking_token_budget`. `max_output_tokens` caps the whole reply.
- The distribution is very skewed. Half of all calls think fewer than 65 tokens, and roughly 5% of calls hold most of
  the cut-able mass.
- **Solved vs failed:** per call, thinking is about the same (v5: 223–271 vs 202–223 tokens/call; gen-b 225 vs 246;
  bf 271 vs 217). Per task, solved runs think less only because they make fewer calls.
- **Thinking per call does not predict success.** Solve rate by quartile of thinking per call:
  - v5 runs: non-monotone (e.g. 0.36/0.15/0.23/0.43);
  - gen-b, n=202: drifts down, 0.35 → 0.32 → 0.24 → 0.22.
  - Nothing here says long thinking buys solves.
- **Estimated wall saved by a cap.** Upper bound, since truncated reasoning may move into visible text (r4 warning).
  Each token costs 22 ms at parity:

  | Cap | budget-fit (from 4096) | v5 family (from 2048) |
  |---|---|---|
  | 2048 | ~360 tok → **~8 s/task (0.13 min)** | — |
  | 1024 | ~1,000 tok → **~22 s (0.37 min)** | ~950 tok → 21 s |
  | 512 | ~2,000 tok → ~44 s (0.73 min) | ~2,100 tok → 46 s |

  Less carried thought also slows prompt growth, so slightly fewer compactions. This is not quantified.
- **v5m-lean** (`submissions/v5m-lean`, thinking 1024) was built but **never run**. No eval dir or trace exists.
  The only external evidence is the forum sweep in r4: 2048 → 50, 4096 → 51 on 129 tasks, with 512 and 1024 unmeasured.
  So 4096 → 2048 is evidenced as neutral, and 1024 is a gamble.

## 3. When does the winning patch appear?

"Final patch edit" means the last successful edit (edit_file, g4edit APPLIED, or sed) to a file that appears in the final diff.
It was detected in 100% of resolved runs.

| Set (call budget) | first patch edit, call p50 | last patch edit, call p50 / mean | resolved with final patch by call 16 / 20 / 24 / 26 |
|---|---|---|---|
| gen-b v5l-b (28) | 9 | 16 / 16.1 | 0.51 / 0.67 / 0.84 / 0.88 |
| bf GGUF calib (28) | 11 | 16 / 16.8 | 0.54 / 0.62 / 0.77 / 0.77 |
| v5c / v5d / v5d / v5e (36) | 8–12 | 12–18 / 17–18 | 0.47–0.62 / 0.59–0.69 / 0.69–0.76 / 0.75–0.88 |

- In time: the final patch lands at p50 ≈ 160 s and p90 ≈ 250–350 s of agent time on Colab.
  Under a 6-minute cap, 88–100% of the v5 solves already have their patch in place.
- **Failures after their last real edit:** 11–21 calls on average (p50 5–10), about 120–170 s.
  These are mostly re-localisation (read_file 2–2.9 per failed task, search 1.4–1.8), then submit, then diffcheck or g4edit --check.
  Very little is spent re-running tests in a loop.
- **Truncation simulation on the anchor's own call counts.**
  - Budget-fit makes about 8.5 s of wall per LLM call: (223 − 15) s over 26.2 calls. Late calls cost the same as early ones (9 s per call on the v5 traces).
  - "At risk" means anchor solves that used more than k calls.
  - P(patch already in place | resolved and over k) is 0.4–0.65 across gen-b, calib and v5.

| Change vs budget-fit | calls cut/task | time saved | anchor solves at risk | expected solves lost (pure truncation, pessimistic) |
|---|---|---|---|---|
| 26 calls | 0.96 | ~8 s (0.14 min) | 4 (all used 28) | ~1.7 |
| 24 calls | 2.07 | ~18 s (0.29 min) | 6 | ~2.4 |
| 22 calls | 3.26 | ~28 s (0.46 min) | 7 | ~3.3 |
| 20 calls | 4.54 | ~39 s (0.64 min) | 8 | ~4.5 |
| `max_time_minutes` 7 | — | ~2 s | 1 | ≤1 |
| `max_time_minutes` 6 | — | ~6 s | 1 | ~1 |

- The loss column is an upper bound. With a lower cap, the budget warning ("Only N remaining… finalize") fires
  earlier. Many 28-call solves are finalise-at-the-warning runs.
- The time-saved column is solid: it is plain arithmetic on the calls removed.
- Minute caps buy almost nothing because the anchor's p90 wall is only 315 s.

## 4. Wasted calls (per task)

| | v5 family (Colab) | gen-b | budget-fit vLLM (Kaggle, n=48) | bf GGUF calib |
|---|---|---|---|---|
| identical repeat (same tool + args) | 1.8–2.5 | 1.5 | 1.8 (mostly run_command 1.1) | 3.8 (edit_file retries; engine artefact) |
| failed edits / attempts | 0.6–1.1 / 5 | 0.6 / 4.7 | 0.67 / 3.85 (17%) | 2.8 / 5.8 |
| budget-refused (call made after budget exhausted) | 0.3–0.6 | 0.44 | 0.27 | 0.19 |
| invalid args (e.g. `scripts/diffcheck.py\`,skill_name:`) | 0.04–0.13 | 0.09 | — | — |
| tool observations >4,000 chars | 2.3–3.9 | 2.5 | — | 3.1 |
| observation chars/task (≈ tokens) | 36–45k (11–14k tok) | 32k (10k tok) | — | 36k (11k tok) |

- `read_file` is the bulk of the context. There are 8–12 reads per task, each 2.6k chars on average (p90 5.8k), about 60% of all
  observation text. Together with the carried thoughts, this is what drives the ~2 compactions per task (20 s each).
- Budget-refused calls are pure waste, about 2–5 s/task: an LLM call whose tool is refused. Exact repeats cost about 15 s/task.
- None of these alone is worth a bundle; together they are worth ~20–30 s.

## 5. Recommended faster budget-fit variants

All variants keep budget-fit's tools, prompt, model and temperature. The baseline is the anchor: 16/54 at 3.71 min/task.
It finished on the hosted scorer, while v5l at 3.93 timed out, so the safe hosted line is somewhere in between.
Margin is the goal. Remember ±3 solves per 54-task run.

| Variant | Exact changes vs `submissions/ext-budgetfit-v5` | predicted min/task (Colab parity) | predicted solves |
|---|---|---|---|
| **A: bf-t2k** | `configs/sampling.yaml`: `thinking_budget: 4096 → 2048`, `max_output_tokens: 8192 → 4096` | ~3.55–3.60 | 16 (≈0 expected loss: forum sweep 50 vs 51; v5 family at 2048 does 16–17) |
| **B: bf-t2k-c24** (test first) | A + `eval_config.yaml`: `max_tool_calls: 28 → 24` | **~3.25–3.35** | 14–16 (expected −1 to −2.4) |
| C: bf-t1k-c26 | `thinking_budget: 1024`, `max_output_tokens: 4096`, `max_tool_calls: 26` | ~3.2–3.3 | unknown: the 1024 effect has never been measured (−2 to 0 guess) |

**Test B first**, paired against ext-budgetfit-v5 on full54 at Colab parity.
- Its time saving (~0.4 min/task) is large next to run-to-run time noise, and it is measurable even though the solve delta is not.
- The predicted solve cost is inside the ±3 noise band.
- If B loses 3 or more, fall back to A, which is nearly free but buys only ~0.13 min.
- C is a different bet: it trades a measured call-budget saving for an unmeasured thinking one. Run it only after B,
  and read its traces for visible-text growth (r4's displacement worry).

Cheap add-ons, not yet costed by a run:
- a prompt line asking for ranged `read_file` windows of ≤80 lines. This targets compactions at ~20 s each;
  one fewer compaction per task ≈ 0.3 min.
- `max_time_minutes: 7` as a tail guard (~2 s/task, ≤1 solve at risk).

## Caveats

- There are no per-call traces for the budget-fit anchor itself. Its decomposition is reconstructed from the anchor summary
  (wall, call counts), the shared vLLM counters (ITL 22.2 ms, prefill 0.58 s/request) and 48 older budget-fit vLLM traces on
  other tasks.
- Truncation estimates replay recorded episodes. They ignore how the agent would behave under an earlier budget warning.
- gen-b timings come from slower hardware with time_scale 1.6. Only its call-index statistics are used above.
- Small denominators throughout: anchor solves at risk are 4–8 tasks.

## Result 2026-10-17 (Colab full54, hosted-cap emulation time_scale 0.61)
v2-fast6 (6 min cap, thinking 2048, out 4096) vs ext-budgetaware-v2 (8 min): 7/54 vs 12/54 solved. Paired: v2 alone solved 5, fast6 alone solved 0, both solved 7. Mean time 3.53 vs 4.20 min/task (-16%); calls 21.9 vs 26.7.
**Verdict:** a clear loss. Cutting the cap or thinking under hosted-like time pressure costs far more solves than r7's estimate. Keep 8 min and thinking 4096. Speed headroom has to come from fewer tokens or calls per solve, not from caps.
Calibration note (n=1): under this emulation v2 scores 12/54 = 0.22, which matches its hosted public 0.22. The unscaled bench gives ~0.30 for budget-fit-class bundles, against 0.15-0.18 hosted. **Use time_scale 0.61 as the hosted-predictive bench from now on.**
