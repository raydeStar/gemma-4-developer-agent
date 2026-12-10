# Paper-track measurements C1, C2, C3, C6, C7, 27 Oct 2026 (Claude)

Owner, 27 Oct: "Yes: I'll join the paper competition. Start the CPU-only paper measurements (C1, C2, C3, C6, C7), and download the 0.24 author's runs.jsonl (195 KB, Apache-2.0) for candidate mining." Scope and claim list: [`SCOPE_LEVERS_2026-10-27.md`](../strategy-reset-20261027/SCOPE_LEVERS_2026-10-27.md) §1.

CPU only, metadata only: outcomes, timings, tool names and token counts from our existing traces. No inference, GPU, Docker, uploads, task content or patches. Rows for the 13 policy-excluded task ids (`experiments/process-v1/policy.json`) are dropped before use. Every script runs with `python -I <path>` from the workspace root and writes its JSON next to itself. The shared loader is [`runs.py`](runs.py): the 16 runs in `research/r21-reset-20261026/runs_extract.json` plus the 26 Oct c32-7m screen and the 27 Oct option A run. It reproduces option A's published counts exactly (513 vs 550 steps; 142,423 vs 142,587 completion tokens).

**Bottom line for the paper:**
- **C2, C6 and C7 hold**, C6 and C7 with sharper wording. C2 now has a fitted model, and C4 has per-variant probabilities.
- **C3 holds only half.** Count-tracking and conditional instructions are ignored. Static prohibitions and format rules are followed 84–100%. Enforced caps are never exceeded.
- **C1 as worded is wrong.** Two full54 pairs do **not** reliably show a +2/54 effect: that needs about 14 pairs. This is the most useful finding for the paper, and it matters for our own plan too (see the end).

---

## C1. Noise floor and detection power ([`c1_power.py`](c1_power.py) → [`c1_power.json`](c1_power.json))

**Data:** 677 v2 episodes on the 54 dev tasks, 9–19 per task, from 16 runs on four hardware setups.

**Where the noise lives:**
- v2 **never** solved 33 of the 54 tasks and **always** solved 4. The other **17 tasks are coin flips** (per-task rates 7%–82%).
- Expected v2 solves: 12.0 of 54. Summed per-task variance, Σp(1−p), is 4.17. That is less than half of what a uniform 22% rate would give (9.3).

**The model.** Each task has its own v2 success rate, smoothed with a weak empirical-Bayes prior. Tasks and arms are independent given those rates. Net-difference distributions are computed exactly by convolution.

**Model checks:**

| What we observed | Model |
|---|---|
| v2 against a byte-identical v2 copy, same run, 20 tasks: **−3, −1, −2** | SD 2.55. Chance of a gap at least this large: 0.33, 0.84, 0.56 |
| v2's own count across nine full54 runs: 13, 10, 10, 12, 11, 14, 14, 14, 12 (mean 12.2, **SD 1.64**) | Single-arm SD 2.04. Slightly over-dispersed, so slightly conservative. These runs span four hardware setups, and that adds nothing visible. |

The scope's "ten v2 full54 runs: 11, 14, 14, 12, 8, …" came from a different run list. The nine above are the ones with traces.

**Detection power**, for a true gain of E tasks per 54 spread as a logit shift across tasks:

| Panel × paired runs | Null SD of net | Threshold for 5% false positives | Power at E = +2 | Power at E = +4 |
|---|---|---|---|---|
| swing20 × 1 | 2.57 | +5 | 12% | 26% |
| full54 × 1 | 2.89 | +6 | 12% | 31% |
| full54 × 2 | 4.08 | +8 | 20% | 55% |
| full54 × 4 | 5.77 | +10 | 40% | 86% |
| full54 × 8 | 8.16 | +14 | 62% | 99% |

- **Paired full54 runs needed for 80% power at 5% false positives:** +1/54 → 54; **+2/54 → 14**; +3/54 → 7; +4/54 → 4.
- **Our rules, read under the model:**
  - Friday's confirm (two full54 pairs, CONFIRMED at pooled ≥ +3): **27% false positives** with no real effect; **64% power** at +2/54. It parks a real +2 only 6% of the time.
  - The v24 screen's ADVANCE (swing20 × 1, net ≥ +2): 28% false positives, 50% power at +2.

**Every v2 variant against v2, pooled per bundle** (null: both arms at v2's per-task rates):

| Variant | Runs | Paired tasks | Pooled net | P(≥ net if no effect) | P(≤ net if no effect) |
|---|---|---|---|---|---|
| **v2-c32** (32 calls) | 4 | 178 | **+11** | **0.03** | 0.98 |
| v2-c32-lean | 1 | 15 | +1 | 0.42 | 0.73 |
| v2-c32-7m | 1 | 20 | 0 | 0.58 | 0.58 |
| v2-t10 (T 1.0) | 1 | 54 | 0 | 0.57 | 0.57 |
| v2-cproof | 1 | 54 | −1 | 0.70 | 0.43 |
| v2-k1024 | 1 | 20 | −1 | 0.72 | 0.42 |
| v2-locator | 1 | 54 | −2 | 0.81 | 0.30 |
| v2-think2048 | 1 | 20 | −2 | 0.84 | 0.28 |
| v2-t04 (T 0.4) | 1 | 54 | −3 | 0.89 | 0.19 |
| v2-notes | 1 | 20 | −4 | 0.96 | 0.08 |
| v2-cproof32 | 1 | 54 | −5 | 0.97 | 0.06 |
| v2-fast6 | 1 | 54 | −5 | 0.97 | 0.06 |
| v2-act | 3 | 128 | −6 | 0.91 | 0.13 |
| v2-skillprobe | 1 | 54 | −6 | 0.99 | **0.03** |
| v2-2phase | 1 | 20 | −6 | 0.995 | **0.015** |

- Across 15 variants, one result at p = 0.03 is about what chance gives (0.45 expected).
- c32 still stands out: it has a mechanism, and it was positive in 3 of 4 runs.
- More variants land significantly *below* v2 than above it: v2 is close to a local optimum for prompt-level changes.

**C1, corrected wording:**
- Identical runs of v2 differ by up to 3 tasks on a 20-task panel (SD ≈ 2.6). The run-to-run noise sits on about 17 coin-flip tasks out of 54; a paired full54 run has SD ≈ 2.9 tasks.
- Detecting a +2/54 gain with 80% power at a 5% false-positive rate takes about 14 paired full54 runs. Two pairs give 64% power at a 27% false-positive rate.

**C4 is now backed:** of 15 variants, only more calls is positive beyond chance (p = 0.03). Five sit below v2 at p < 0.1 (two-phase, skill probe, cproof32, fast6, notes).

---

## C2. The public top is max-of-N ([`c2_maxofn.py`](c2_maxofn.py) → [`c2_maxofn.json`](c2_maxofn.json))

**Inputs:**
- Public score = k/58, truncated to two decimals.
- Four single hosted draws of the exact v2 artifact: **ours 11/58** (57671612, 27 Oct), icfoer 9/58, cosmorin ≤ 8/58 twice.
- The 26 Oct leaderboard: 4 teams at 14/58, 44 at 13, 198 at 12, none above.
- Entry counts: the 0.24 teams have 17, 7, 17 and 19; v2's author scored 0.22 with 23.

Source for everything but our draw: `research/r21-reset-20261026/EXTERNAL_2026-10-26.md`.

**Model:**
- Task heterogeneity comes from C1's per-task rates, shifted on the logit scale to fit the four draws by maximum likelihood.
- Sensitivity runs: homogeneous tasks, and a run-level "hosted day" shift with SD τ of 0.25 or 0.5.

**Results** (main model; the sensitivity range follows each row where it matters):

| Quantity | Value |
|---|---|
| v2's true hosted mean | **8.5 / 58 = 0.146** (95% likelihood interval 6.4–10.6, i.e. 0.11–0.18). Sensitivity: 8.0–8.5 |
| SD of one hosted draw | 2.0 tasks (2.0–3.1) |
| Expected best of 7 / 17 / 23 draws | 11.2 / 12.1 / **12.4** (0.21). Sensitivity for 23: 12.4–14.6 |
| P(best of 17 ≥ 14/58) per team | **11%** (11%–58%); ≥ 15/58: 3% |
| If all 246 teams at ≥ 12/58 had a v2-class bundle and 17 entries | expect ~119 teams at ≥ 13, ~41 at ≥ 14, ~11 at ≥ 15. **Observed: 48, 4, 0** |
| A v2-class team's expected private score (better of two fresh draws on 62 tasks) | **10.2 / 62 = 0.165** |

**Reading:**
- The 0.22 is a typical best-of-23 for v2.
- A 0.24 is an ordinary outcome for a v2-class team with ~17 entries.
- The board's top is *thinner* than "everyone near the top runs v2-class many times" would produce. So nothing on the public board requires a bundle better than v2-class.
- On private, the public number buys nothing: each pick is a fresh draw.

**C2, corrected wording:** The public top needs no bundle better than v2-class. v2's hosted mean is about 8.5/58 (0.146; 95% 0.11–0.18), with about 2 tasks of SD per draw. So the best of 23 draws averages about 12.4/58 (0.21), and about 11% of v2-class teams with 17 entries reach 14/58 (0.24). A v2-class team's expected private score is about 0.165.

**Limits:**
- Four draws only.
- The hidden tasks' heterogeneity is borrowed from our dev tasks.
- Teams' bundles and entry counts are unknown beyond the few published.

---

## C6. Thinking caps under fixed limits ([`c6_thinking.py`](c6_thinking.py) → [`c6_thinking.json`](c6_thinking.json))

Two clean pairs, where only `thinking_budget` differs. Same run, same 20 tasks.

| | v2 vs k1024 (option A, Kaggle L4) | v2 vs think2048 (Colab A100) |
|---|---|---|
| Completion tokens per turn | 279 → 259 (−7%) | 315 → 290 (−8%) |
| Turns ≥ 2,048 tokens | all gone (−100%) | +7% (cap 2,048 + visible text) |
| Model turns (steps) | **+7.8%** | **+3.0%** |
| Total completion tokens | **+0.1%** | **−5.1%** |
| Agent seconds | **−0.9%** | **−2.7%** |
| Episodes ending at a cap (time, or every call used), v2 / capped arm | 12 / 11 of 20 | 14 / 15 of 20 |
| Agent seconds where v2 hit the time cap | **−14.5%** (4 tasks) | **−8.8%** (8 tasks) |
| … where v2 used every call | +4.7% (8 tasks) | +7.1% (6 tasks) |
| … where v2 finished early | +3.2% (8 tasks) | −3.0% (6 tasks) |
| Solves | 12 → 11 | 9 → 7 |

Side row, confounded (thinking 2048 + output 4096 + 6-min cap + prompt edit), v2-fast6 on 54 tasks: −21% tokens, −20% time, solves 12 → 7. Cutting the clock saves time; it also costs solves.

**C6, corrected wording:**
- Under fixed call and time limits, a per-turn thinking cap works per turn (−7% to −8% tokens per turn) but not per episode. The agent takes 3–8% more turns, so total completion tokens move only −5% to +0%, and agent time −1% to −3%.
- The only saving is on episodes that would have run into the clock (−9% to −15%). On episodes that use every call, the capped arm is 5–7% slower.

**Strength:** two clean 20-task pairs on two hardware setups, in agreement. Moderate.

---

## C7. Edit failures ([`c7_edit_failures.py`](c7_edit_failures.py) → [`c7_edit_failures.json`](c7_edit_failures.json))

Same definition as [`edit_failure_check.py`](../strategy-reset-20261027/edit_failure_check.py), which this reproduces exactly (415 episodes, 17.3%, 31.2% vs 36.1%). New: a **within-task** comparison. Per task, solve rate with a failed edit minus without, weighted over tasks that have both, with a task-level bootstrap.

| Arm | Episodes | With ≥ 1 failed edit | Raw solve rate, clean / failed | Within-task difference (95% CI) | Seconds lost per episode |
|---|---|---|---|---|---|
| v2 (27 Oct set) | 415 | 17.3% | 31% / 36% | **−2 pp** (−15, +11), 35 tasks | 8.3 |
| v2, all runs | 455 | 18.5% | 35% / 39% | −3 pp (−14, +11), 36 tasks | 8.6 |
| v2-c32 (traced: r3, r4) | 70 | **24.3%** | 35% / 41% | n/a (4 tasks) | **16.8** |
| v2-c32-7m | 20 | 10% | 79% / 50% | n/a | 2.7 |
| All v2-lineage arms | 1,138 | 17.4% | 35% / 33% | −6 pp (−17, +9), 47 tasks | 8.5 |

**C7, corrected wording:**
- Failed edits (ADK argument rejections and FileEditErrors) occur in 17–24% of episodes and cost 8–17 s per episode on average.
- Within a task they are not associated with failure: −2 percentage points for v2, 95% CI −15 to +11 over 35 tasks.
- The raw comparison (36% vs 31%) flatters them only because they occur on tasks the agent engages with.
- More calls (c32) roughly doubles the time lost to them.

---

## C3. Instructions vs enforced limits ([`C3_ACTIVATION.md`](C3_ACTIVATION.md), [`c3_activation.py`](c3_activation.py) → [`c3_activation.json`](c3_activation.json))

Measured by a Claude subagent from step metadata over the same 18 runs. Each instruction was tested only on arms whose prompt copy carries its exact text. Its call counter matches the harness's own `(used/max used)` numbers in 8,498 of 8,498 warnings. I reran the script, which reproduced its JSON byte for byte. I also checked the enforcement totals independently from the raw rows: 1,732 episodes, 1,246 traced, 565 time-capped, 0 over the call cap, 802 exactly at it, at most 71 model calls. All match.

**As worded, C3 is half right.** Prompt instructions split into two kinds.

| Kind | Examples (followed / applicable episodes) | Same-run control without the line |
|---|---|---|
| **Count-tracking or conditional on a mid-episode event: mostly ignored** | Edit by call 12, which is in v2's own prompt: **301/1,061 (28%)**; v2 controls 140/503. Scout ≤ 10 calls: **3/40**. Edit right after the budget warning: **0/52**. Edit when 4 calls remain: 8/53. Heredoc after two failed edits: 1/19. No edit_file retry after an argument error: 0/7 | 0/26, 6/55, 0/2: adding the line did not move behaviour |
| **Static prohibitions and command format: followed** | Never use the graph tools: **990/990**. No full test suite: 1,089/1,098. At most 2 test commands: 212/225. `timeout` prefix: 188/225. Scout ran no test and wrote no file: 40/40 | — |
| **Named first call: partly followed** | 33–81% (locator 18/54, graphfirst 3/8, skill probe 43/54, v5l 44/54) | — |
| **The stated budget** | A prompt saying "28 calls" under a 32-call cap: 57/105 stayed ≤ 28. A prompt saying 32: 25/54. The number in the prompt doesn't change call use | — |

**Enforced limits:**
- The call cap was exceeded in **0 of 1,732** episodes. 536 over-cap calls were attempted and all were refused.
- **0 of 1,246** traced episodes issued a call after the time cap.
- The 80-turn limit was never reached, so it is untested.
- The harness `budget_warning` is a signal, not a limit. Of 277 v2 episodes that reached it without an edit, 5% edited on the next call and 50% never edited.

**Re-verification of the scope's old numbers:**
- "Self-counting 1 of 53 steps" has no receipt; only STATUS lines state it. Drop it.
- "Mandatory first call 4/8": it was the *first* call in 3/8; 4/8 is "called it at all".
- bf-tools22 "all 8 used the full 22": 7/8. "Moved edits earlier" holds on dev8 (4 earlier / 3 same / 1 later), not on coinflip8 (4 / 0 / 4).
- The 2phase grades note "fixer gets 0–3 calls": wrong in 6/40 episodes, where the fixer got 9–16.

**C3, corrected wording:**
- Gemma 4 31B rarely follows prompt instructions that require tracking its own call count or reacting to a mid-episode event: edit by call 12 in 28% of 1,061 episodes, a ≤ 10-call scout budget 3/40, an edit after the budget warning 0/52. Adding such lines did not change behaviour against same-run controls, and changing the budget stated in the prompt did not change call use.
- It does follow static prohibitions and command-format rules (84–100%), and a mandated first call in 33–81% of episodes.
- Harness-enforced call and time caps were never exceeded (0/1,732; 0/1,246). The 536 attempted over-cap calls were all refused.

**Caveats:**
- The tests are metadata proxies: edit detection misses `python -c` writes, and "exploration" is a weak proxy.
- Only six instructions have a same-run control, and four of those have ≤ 26 applicable episodes.
- The counts are episodes, not independent tasks.

---

## Mining the 0.24 author's practice runs ([`idris_runs_mining.py`](../strategy-reset-20261027/idris_runs_mining.py) → `.json`)

**The data:**
- Downloaded with owner OK: `research/external/20261027/muhammedidris28_gemma4-agent-runs_runs/runs.jsonl`. It is 195,077 bytes, SHA-256 `428c8702…cd42`, Apache-2.0.
- 574 rows, 18 runs of v11–v22b. 58 rows on excluded task ids were dropped unread.

**What it cannot do:**
- **It has no v24 runs.**
- **None of its 56 tasks (fastapi, rich, requests) are in our 54.**
- So it cannot say which of our tasks v24 solves.

**What it shows:**
- **His own versions swing as much as ours do.** On the same 42 tasks: v20_base 17, v20 12, v21 8, v22b 8. On the same 22 tasks, six versions scored 13, 10, 10, 11, 10, 7. His public jump to 0.24 came after local scores like these, which fits C2.
- **The "edit by call 12" signal** (v24's prompt rule):
  - Within a task, episodes whose first source edit lands by step/call 12 solve more often: **+7 pp** in his runs (40 tasks), **+13 pp** in our v2 traces (24 tasks).
  - Only 27% of our v2 episodes edit that early.
  - The raw gap (57% vs 20% in ours) is mostly task difficulty.
  - This is correlation. An episode that finds the fault quickly both edits early and solves.
  - **Correction after C3:** v2's own prompt already says "You MUST have edited a source file by call 12", and the model follows it in 28% of episodes. v24's version of the rule is not a new mechanism. Prompt text has not been able to force an early edit (C3), so this correlation is not, by itself, a lead for a prompt change.

---

## What this means for our plan (not a decision; the owner's call)

1. **Friday's confirm is a harm filter, not a proof.**
   - Two full54 pairs park a true +2 only 6% of the time.
   - But CONFIRMED also fires 27% of the time with no real effect.
2. **No feasible test can prove +2/54 before 2 Dec.** About 14 pairs per candidate would be needed.
   - **The practical rule:** pool every paired run of a candidate against v2, from any hardware, and pick finals by the pooled estimate.
   - c32's +11 over 4 runs remains the strongest signal we have.
3. **Expected private score of a v2-class team: about 0.165.** The owner's +0.03 target means about +2 tasks per run of true mean. That is real but small, and the public board will not show it.
