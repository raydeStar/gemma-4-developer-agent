# Candidate grades on the v2 base, 27 Oct 2026 (Claude)

Owner ask: "grade all remaining candidate ideas together (solve-side first), CPU-only, so Friday's timeout-branch quota has a pick ready." The method is the standing rule (memory, 2026-10-08): evidence × size of the failure class × hosted relevance × cost to a decision. This replaces the grades in the 26 Oct plan §6/§10 and adds today's option A and edit-failure results. The older tables in `STATUS.md` and `research/candidate-grades-20261017.md` are kept as history.

## 1. The evidence: every v2-lineage variant against v2, paired

Bench runs at scorer-pressure timing. W/L = tasks the variant won/lost against v2's arm in the same run. Duration = summed task duration vs v2. From `research/r21-reset-20261026/runs_extract.json` plus the 26 and 27 Oct L4 screens.

| Variant (change from v2) | Runs | Tasks | Net (W/L) | Duration |
|---|---|---|---|---|
| **v2 byte-identical repeat (noise)** | 3 | 20 each | **−3, −1, −2** | +0.4 to +3.7% |
| **v2-c32 (32 calls)** | 4 | 54, 54, 54, 16 | **−3, +8, +3, +3 = +11 (20W/9L)** | +3.0, −2.7, +6.0, −6.4% |
| v2-c32-lean (c32 + tail-trim prompt) | 1 | 15 | +1 (4/3) | −2.1% (timed out hosted) |
| v2-c32-7m (c32, 7 min) | 1 | 20 | 0 (5/5) | −8.5% |
| v2-k1024 (thinking 1024) | 1 | 20 | −1 (1/2), stable-task loss | −3.1% (agent −0.75%) |
| v2-think2048 | 1 | 20 | −2 (1/3) | −4.0% |
| v2-fast6 (6 min + thinking 2048) | 1 | 54 | −5 (0/5) | −15.9% |
| v2-t10 (T 1.0, top_k 64) | 1 | 54 | 0 (4/4) | +6.8% |
| v2-t04 (T 0.4, top_k 64) | 1 | 54 | −3 (3/6) | +2.2% |
| v2-act (action rules) | 3 | 54, 54, 20 | −2, −3, −1 | +4.1, −3.5, −1.3% |
| v2-notes (compaction notes) | 1 | 20 | −4 (2/6) | +2.9% |
| v2-cproof / v2-cproof32 (check-proof) | 1 | 54 | −1 / −5 | −3.8 / −1.8% |
| v2-locator / v2-skillprobe (skills) | 1 | 54 | −2 / −6 | −2.1 / −8.9% |
| v2-2phase (two sub-agents) | 2 | 20 | −6, −6 | +13.7, +9.4% |
| v2-12b (12B model) | 2 | 20 | 3/20 mean vs 7.5 | 11 and 17 timeouts |
| v2-rft (LoRA on v2's own solves) | 2 | 54 | −5 (3/8) | slower per call |

**What this says:**
- Identical runs move by up to ±3 on 20 tasks, so a single run cannot separate anything under about ±3.
- Prompt rules, skills, sub-agents, sampling, thinking cuts, a smaller model and LoRA have all been tried on v2. Not one of them is positive.
- The only lever with a positive paired record is **more tool calls** (c32): +11 over 4 runs. At v2's time limit it does not fit the hosted wall. At 7 minutes it fits, but its swing20 run gave net 0.
- Option A adds one more lesson today: with call and time limits fixed, savings in thinking per turn become extra turns, not shorter episodes (completion tokens unchanged, steps +7%).

## 2. Grades

### Solve-side

| # | Candidate | Targets | For | Against | Expected vs v2 (per 54) | Cost | Grade |
|---|---|---|---|---|---|---|---|
| S1 | **c32-7m, full54 confirmation ×2** (staged) | Call-starved tasks, inside the wall | c32's +11 over 4 runs; c32-7m kept equal solves at 0.915 of v2's total time | The 7-min cut cost 3 of 5 late-edit tasks; swing20 net 0 | −2 to +2, duration ≈ 0.91 | 22.8 h expected, 26.5 h cap; staged, readout fixed | **A−** |
| S2 | **Idris v24 replica** (v2 limits, T 1.0 / top_k 64, short 3.2 KB "edit by call 12, submit early" prompt): swing20 screen vs v2 | Unknown; the only published 0.24 config | One 0.24 draw (author attributes it to sampling) | Same author's v17 drew 0.17 then 0.13; our T 1.0 alone: net 0, +6.8% time; prompt rules on v2 have never helped | −2 to +2; time +0 to +7% (bad for the wall) | ≈ 4 h; build + CPU check ≈ 1 h | **C+** |
| S3 | Edit-failure fix (prompt: copy `old_string` from the last read; no backtick-terminated strings) | Failed-edit loops | Real and common: 17% of v2 episodes, 285 ADK rejections | Affected episodes solve as often as clean ones (36% vs 31%); prompt-only fixes have unproven activation | 0 to +1; ≈ −3% time | ≈ 4 h + a mechanism check | **C** |
| S4 | Contrastive "commit at the warning" rule (10-18 list) | No-edit at the call cap | Late edits resolve 9/48 in budget-fit traces | v2 already has budget rules; act/notes rules lost | −1 to +1 | ≈ 4 h | **D** |
| — | Verification skills, locator, sub-agents, notes, 12B, LoRA RFT, sampling alone | — | — | Measured on v2 and closed (table above) | — | — | **Parked** (reopen only with new evidence) |

### Time-side (wall margin; matters only if v2 does not finish on our account)

| # | Candidate | For | Against | Expected | Cost | Grade |
|---|---|---|---|---|---|---|
| T1 | **c32-7m** (same runs as S1) | 0.915 of v2 on swing20; budget-fit finished ×2 at ≈ 0.925 | One 20-task run; bracket from one run | Wall-safe v2-class bundle | as S1 | **A−** |
| T2 | Thinking off (`thinking_budget: 0`), with c32 calls | Forum: about 3× faster per task; 12 tasks showed no change | Same forum, 129 tasks at generous time: 23 vs 48 solved. Option A shows the model fills saved time with turns | Large time cut; −3 to +1 solves | ≈ 4 h | **C** |
| T3 | c32 at 7.5 min | Recovers part of the late-edit window (337 s vs 315 s at scale 0.75) | ≈ v2's own time, so v2's wall risk; c32 at ≈ 1.00 timed out | −1 to +3 solves; ≈ +0% time | ≈ 4 h | **C** (only if v2 finishes) |
| T4 | `max_turns` guard | Ends schema-error loops | Solves recover from loops on turns 38–69 | Loses 3–4 solves at 40 | — | **Parked** (3 of 3 reviews) |

## 3. Pick for Friday's timeout-branch quota

**Run S1/T1, the staged c32-7m vs v2 full54 confirmation ×2, in the timeout branch too.** Friday then runs the same thing whichever way the anchor goes.

- If v2 times out on our account, c32-7m is the strongest wall-safe v2-class bundle we have (0.915 of v2, against budget-fit's 0.925, which finished twice). Its full54 solve record is exactly what we would need before banking hosted uploads of it.
- Nothing else has evidence worth 26 hours. S2 and T2 are each a C-grade 4-hour screen, and a 20-task run cannot see effects under ±3.
- The repaired readout already handles both outcomes: CONFIRMED, WALL-SAFE EQUIVALENT, SOLVE-EQUIVALENT NOT WALL-SAFE, or PARK.
- **Leftover quota:** ≈ 7 h if both runs cost what we expect, but only 3.5 h if both hit their caps. That can fund S2, the v24 replica screen (≈ 4 h expected, 5 h cap), if the owner wants the one external lead tested and the live quota covers it after the confirmations. Build and CPU-check it beforehand, on CPU only.

**What a confirmation cannot do:** show the +0.03 we want. Its best realistic result is "c32-7m is v2-class and wall-safe", which lets us bank completed draws (E[max of 2] ≈ +1 task). No graded candidate has evidence of the true +2 tasks per run needed. The honest gap remains open.

## 4. Re-grade triggers

- Anchor 57671612 finishes → no change; Friday is confirm ×2 as planned.
- Confirm reads PARK → c32 is closed; the v2-class banking plan falls back to v2 itself (or budget-fit if v2 timed out).
- A new external bundle above 0.24 with published files → grade it against this table first.
