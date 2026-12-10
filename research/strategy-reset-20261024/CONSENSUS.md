# Advisor comparison — 24 October 2026

Status: **no consensus established**. The owner is obtaining independent advice. No Google or Anthropic response has been received or inferred by this session.

Read the neutral brief first. Preserve incoming replies in separate files rather than rewriting their arguments into agreement. Record actual model/version and date when supplied; do not infer them from provider names.

| Review | Primary recommendation | Strongest objection | Decisive test | Status |
|---|---|---|---|---|
| This Codex assessment | Valid public-behavior evidence leading to bounded source repair; diagnose action before autonomous evidence acquisition and full-task integration | Low reachable coverage, feedback may be wrong, and generation/correction may not fit the unchanged budget | Existing R19 diagnostic; then only a justified evidence-acquisition test | Complete; see ASSESSMENT_AND_SPRINTS.md |
| Owner's Google review (Antigravity / Gemini, 2026-10-24) | **Concurs with Anthropic on the target pool (`Cat A` no-source-edit = `71.6%` / `8.29` tasks/run of Cohort 1 failures vs `Cat C` wrong-patch = `21.0%` / `2.43` tasks/run; `83.7%` of completed Cohort 1 edits pass).** Recommends rescuing `Cat A` via (1) **Single-agent Call-29/Compaction-Cliff Relief** (`max_tool_calls: 28->32` to shift `budget_warning` from call 18 to 22 past step-15 compaction + 1-read post-warning allowance + `/tmp/test_repro.py` hygiene so `git add -N .` never captures `repro.py`), and (2) **Gating Anthropic's `ParallelAgent` on shared-session compaction (`event_retention_size=5` across interleaved branches) & `max_tool_calls=50` wall-clock bleed** | Earlier `v2-cproof` lost `20` vs `25` (`4W/9L`) because banning reads at Call 18 (`budget_warning` at `28` calls) forced blind post-compaction edits (`pydicom_1050`). For `ParallelAgent`, ADK `EventsCompactionConfig` shares one `Session.events` stream (`interval=15`, `retention=5`) across branches and shared `max_tool_calls=50` delays `budget_warning` | **M0 (CPU/local):** Check `ParallelAgent` event-retention collision (`M2`) + run **8-task Call-29 + Canary paired screen** (`4` Call-29 cliff tasks + `4` canaries incl. `pydicom_1050`: require `>=+2` wins, `0` canary losses, `<=+3%` wall time) | Complete; see [`research/r20-drawing-board-assessment-20261024.md`](../r20-drawing-board-assessment-20261024.md) and [`BRIEF_FOR_ADVISORS_2026-10-24.md`](../../BRIEF_FOR_ADVISORS_2026-10-24.md) |
| Owner's additional OpenAI review, if any | Pending | Pending | Pending | Not received |
| Owner's Anthropic review (Claude Opus 5.5, Claude Code desktop session, 2026-10-24) | Use idle batch capacity: `ParallelAgent[primary v2, second attempt in a private copy]`, combined by "primary's patch unless empty". Park the verification/feedback lane, since its reachable pool is about a third the size of the empty-patch pool. | Unsupported by staff ("we don't support parallel calls"); a batch slowdown could break the ~1%-margin 12 h wall; branch-cancellation behaviour unobserved | M1: decode slowdown at 2 concurrent sequences on Kaggle 4×L4 (≤10% to proceed). M2: harness behaviour of the ParallelAgent on the local 4090. | Complete; see [r20 assessment](../r20-reset-20261024/ASSESSMENT_AND_PLAN_2026-10-24.md) |

## Facts surfaced 2026-10-24 that the neutral brief lacks (Anthropic session; share with every adviser)

Each fact carries its source so it can be checked rather than trusted.

1. **The private score is the better of the two selected submissions.** Host reply, [752220](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752220), 10-23.
2. **Two-attempt arithmetic on 6 v2 full54 runs at scorer pressure.** Run with `resolved` flags and patch sizes only (scratchpad `union.py` / `union2.py`; method in the r20 doc section 4b).
   - Single run: 12.83/54.
   - Oracle union of two runs: 16.20.
   - "Run A unless A's patch is empty": 15.07.
   - 64% of discordant losses (65/101) are empty patches.
3. **Reach crux for the verification lane, using Codex's own net = q·a·r − h.**
   - Per v2 run, the failures on the 20 tasks v2 has ever solved split into:
     - **2.50** with a non-empty wrong patch, so q ≈ 4.6% of tasks;
     - **4.67** with an empty patch, so q ≈ 8.6%.
   - Codex's illustrative a=.75, r=.4 on the wrong-patch pool gives ≈ 0.75 tasks/54 before harm.
   - The empty-patch pool is about 1.9× larger, and a no-judge rule already captures +2.2.
4. **ADK 1.36.1 and swegemma 0.2.11 code** (pinned wheels):
   - ParallelAgent runs branches concurrently (`asyncio.TaskGroup`).
   - There is no harness lock on model calls.
   - Tools are synchronous and per agent.
   - The tool budget is shared.
   - Staff's one-line answer was "we don't support parallel calls" ([743964](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743964)).
5. **Gemma emitted 0 multi-tool-call responses** in 8,923 v2 agent steps (330 traces).
6. **Independent 1,726-run audit (Google Antigravity session) confirms Anthropic's pool math and surfaces 3 `google_adk-1.36.1` / `swegemma-0.2.11` code hazards for `ParallelAgent`:**
   - Across all 7 base `v2` Full54 runs (`378` episodes), on the `24` Ever-Solved tasks (`Cohort 1`), `v2` solves **`87 / 104 = 83.7%`** whenever it completes a tracked source edit. Of the `81` Cohort 1 failures (`11.57/54` per run), **`58 / 81` (`71.6%`, `8.29/54` per run: `5.00` empty + `3.29` untracked `repro.py`-only diffs) are `Cat A` (`no_source_edit`)**, vs only **`17 / 81` (`21.0%`, `2.43/54` per run) `Cat C` (`wrong_completed_patch`)**.
   - Trace inspection of `pvlib_1160`, `pvlib_1165`, and `pydicom_965` shows the agent localizes the right file early, loses `read_file` outputs at step-15 compaction (`EventsCompactionConfig`), and **emits the winning `edit_file` on Tool Call 29 (1 call after `max_tool_calls=28` expires)** with `2–5` minutes of wall time still remaining.
   - Static inspection of `google_adk-1.36.1` (`google/adk/apps/compaction.py` & `contents.py`) reveals 3 hazards that `M2` must test for `ParallelAgent`:
     1. `_ensure_compaction_summarizer` (`compaction.py:445-458`) is called by post-invocation compaction (`compaction.py:709, 715`) with `agent=app.root_agent` and **raises `ValueError('No LlmAgent model available for event compaction summarizer.')`** if `app.root_agent` is `ParallelAgent` and `config.summarizer` is still `None`.
     2. `_events_to_compact_for_token_threshold` (`compaction.py:474-490`) does **not** filter `session.events` by branch: when either branch hits `14,336` tokens, it keeps only the last `5` events across both branches combined and replaces all earlier events from both branches with a single `branch=None` summary (`contents.py:400`), starving the slower branch of its recent raw tool outputs.
     3. If the fast `second` branch finishes at $t \approx 90\text{s}$ while `primary` is still reading `/workspace` (`git diff --quiet` is true), copying `/tmp/b` into `/workspace` immediately will clobber `/workspace` mid-flight before `primary`'s first edit.

## Amendment 2026-10-24 ~09:15 MDT (Anthropic session): Sprint 0 measured. ParallelAgent lever CLOSED.

Evidence: `eval/dev-loop/20261024-sprint0/READOUT_2026-10-24.md`. The owner authorised both GPU runs.

- **M1, Kaggle 4×L4, scorer vLLM flags:**
  - per-token decode at 2 concurrent sequences is **1.15× solo**; 3 sequences 1.37×, 4 sequences 1.82×;
  - one decode while the other sequence prefills a ~2.5K-token tool output: **2.46×**;
  - solo is 28.1 ms/token, stable across blocks.
  - The kill rule was > 1.10, so the lever is closed on economics alone.
- **M2, real swegemma/ADK harness, local 4090:**
  - Mechanics work: concurrency, cancel-on-submit, and the cap path grading the handed-over patch.
  - The run **crashed on 1 of 2 real tasks** with `ValueError: No function call event found for function responses ids` inside the ParallelAgent TaskGroup. Timestamp-range compaction cuts across interleaved branch events. This confirms the spirit of Google's hazard #2. Google's hazard #1 (no summariser) was not observed: the summariser call ran in both real tasks.
  - The second branch read for 20 and 26 calls and never edited.
- **Agreed now by all three reviews:** no-edit (Cat A) is the larger reachable pool.
- **Anthropic now backs Google's single-agent call-budget lever** as the next candidate, with three caveats:
  1. The README says `compaction_interval = 5`, not 15. Compaction is token-triggered.
  2. 28 → 32 calls costs about **+3.0% mean task time**, measured on v2 traces: 30% of runs end at the call cap before the time cap. It needs a wall offset such as v2-tidy's lines (about −5%).
  3. Test the config change alone, without the post-warning prompt rule, on 2 paired full54 runs rather than 8 tasks.

## Reconciliation rules

1. Resolve factual disagreements using artifact/runtime/source evidence first.
2. For each proposal, record targeted population, observable treatment, comparator, supported deployment path, cost and a result that would refute it.
3. Agree on a prediction and a test, not just a name such as verification or recovery.
4. Count shared citations once. Three models summarizing one paper are not independent corroboration.
5. Prefer a cheap discriminating experiment over parallel implementation of all proposals. At most one new mechanism enters an expensive full-task comparison at a time.
6. Preserve minority objections and unresolved facts. If the preferred action changes, write a dated amendment with the new evidence; do not erase the original recommendation.

## Decision record to complete after replies

- Chosen next question: pending owner/advisor reconciliation.
- Evidence for the choice: pending.
- Strongest unresolved objection: pending.
- Exact experiment version and control: pending.
- Resource ceiling and fresh availability: pending.
- Advance / park criteria: pending.
- New inference, training or upload launched from this document: none.

## Amendment 2026-10-24 ~14:05 MDT (Anthropic session): Google's call-budget lever passes its screen

`v2-c32` (v2 with `max_tool_calls: 32`, nothing else) vs v2 on Vertex, 2 paired full54 runs, time scale 0.61:
- c32 **28** vs v2 **23**: 10 wins, 5 losses; mean task time +0.3%.
- The runs disagree sharply: r1 −3, r2 +8.
- Excluding flagged rows and the exposure-flagged task: +4.
- 5 of r2's wins used calls 29–32.

This meets the pre-set advance rule. The owner's standing rule sent it to a hosted exploratory upload: submission **57605562**, archive `306cbf42…`.

Confirmation still needed: 2 more paired runs, plus the hosted finish on the 12 h wall. A Kaggle 4×L4 replicate is running. Readout: `eval/dev-loop/20261024-c32/READOUT_2026-10-24.md`.

## Amendment 2026-10-24 ~15:00 MDT (Anthropic session): Codex's R19 run, plus R19b at the owner's request

- **R19** (2 executable actions per continuation): the model never reached an edit in either arm.
- **R19b** (v2's real remaining budget, about 10 calls):
  - **both** the asserted and the diagnostic feedback repaired **both** defective states;
  - both working states were left untouched.
- Under R19's own rule, assertion format brings no lift.
- The wrong-patch lane's bottleneck moves upstream, to obtaining a discriminating check with budget left. That is Codex's Sprint 2 question.
- Readouts: `eval/dev-loop/20261024-r19/`.

## Amendment 2026-10-24 ~21:15 MDT (Anthropic session): v2-c32 accepted under the pre-registered sequential rule

Four paired runs of c32 vs v2:

| Run | Engine | Net |
|---|---|---|
| 1 | Vertex full54 | −3 |
| 2 | Vertex full54 | +8 |
| 3 | Kaggle 4×L4 full54 | +3 |
| 4 | Kaggle 4×L4 swing16 | +3 |
| **Total** | | **+11 (z 2.57)** |

- Mean task time is about unchanged.
- Google's call-budget lever is the first change all three reviews can point to as a measured gain over v2.
- Still open: the hosted wall (submission 57605562), and how much of the gain is the extra calls versus the later budget warning.
