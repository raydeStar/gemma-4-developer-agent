# Candidate grades on the v2 base (2026-10-17, Claude)

Base: ext-budgetaware-v2 (Igor Zharov, public 0.22; our scorer-pressure bench at time_scale 0.61 gives 12/54).
Lesson from the bench: time pressure binds. Cutting caps or thinking with v2-fast6 lost 5 solves and won 0, so changes that add calls or tokens are suspect.

| Idea | Grade | Why |
|---|---|---|
| LoRA RFT adapter (in training) | A | Main bet. Must beat the base under 0.61 despite the ~20% decode tax. |
| Compaction notes: one short text line with each tool call, so ADK summaries keep findings (#744794: compaction drops tool results, then the model repeats calls) | B+ | Targets a known harness flaw. Costs a few tokens. |
| Token diet: read_file windows of 80 lines or fewer, grep -n with context instead of whole-file reads | B+ | Fewer prompt tokens means compaction comes later (about 0.3 min a task) and more work fits under the cap. |
| Thinking 2048 alone, cap kept at 8 | B- | fast6 mixed thinking with the cap. r8: thinking length doesn't predict success. A cheap screen arm. |
| 12B model on the v2 prompt | B- | About 2x faster under the cap, but 12B was weaker in earlier bundles. |
| Hanh rules (v2 + 3 rules) | C | Its scored version got 0.18 hosted, under v2's 0.22. Weak negative. |
| verify-fix diffcheck skill | C | About 25 s a task in tools; it hurts under pressure. |
| RETRACE reviewer | C | Extra calls under pressure. Its reported gains were at larger budgets. |

First screen (3 arms, swing subset): v2 / v2-notes / v2-tokendiet. Second: v2 / v2-think2048 / v2-12b.

## Screen 1 result (2026-10-17, swing20 × 4 arms, A100-40, scorer-pressure scaling; delivered 0.654)
| arm | solved | min/task | vs v2 |
|---|---|---|---|
| v2 | 9/20 | 5.56 | baseline |
| v2 (byte-identical repeat) | 6/20 | 5.58 | 1W/4L, net -3 (pure noise) |
| v2-notes | 5/20 | 5.72 | 2W/6L, net -4, p=0.29 |
| v2-think2048 | 7/20 | 5.34 | 1W/3L, net -2, p=0.63 |

**Verdict:** neither candidate beats v2. The repeat arm shows that ±3 is noise. Notes is net -4 and slower, so it's dropped. Think2048 saves only 4% of time and is net -2, so it's dropped. v2 averages 7.5/20 across its two arms. Prompt tweaks on v2 now sit inside the noise; the LoRA is the lever.

## Screen 2 result (2026-10-18, swing20 × 2 arms, v2 on 12B, A100-40, time_scale 0.61)
v2-12b scored 5/20 and its byte-identical repeat 1/20 (11 and 17 timeouts), averaging 3/20 against v2-31B's 7.5/20. Per-call time was 0.56× that of 31B, but the 12B model burns its time cap without finishing. **Dropped.** "12B + more calls" isn't worth testing either, because the plain swap already times out more.
LoRA full54 eval (v5l-rft vs v5l): finished 108/108 with 24 solved in total, then the runtime died before uploading. Per-arm split lost; rerun pending a bench hardening fix (periodic snapshots, adapters left out of evidence).

## Screen 3 (2026-10-19, swing20 × 4 arms, delivered time scale 0.653): v2-act
v2 11 and 9 (mean 10.0) against v2-act 10 and 11 (mean 10.5). No-edit runs on solvable tasks: 19% (v2) vs 12% (v2-act). **Neutral:** below the 10-point advance bar and solves within noise. Kept as an optional add-on, not a candidate on its own.

## Screen 4 (2026-10-19, swing20 × 4 arms, delivered time scale 0.696): v2-2phase, clear loss
v2 8 and 7 (mean 7.5) against v2-2phase 2 and 2. Both copies of 2phase lost 0W/6L (p=0.03 each). No-edit on solvable tasks: v2 0-1/9, 2phase 4-6/9.
**Cause (from traces):** the scout ignores its "≤10 calls" guidance and uses nearly the whole 28-call budget reading and searching. The fixer then gets 0-3 calls, or none. The scorer has no per-agent call limit and callbacks don't run, so the handoff can't be enforced. **Multi-agent splits are dead under this harness** unless the model obeys budget text, and it doesn't. Dropped.

## v2-act full54, two runs (2026-10-19/20, scorer-pressure scaling)
- r1, Colab A100-80 (0.549): v2 11, v2-act 9 (1W/3L).
- r2, Vertex A100-40 (0.61): v2 14, v2-act 11 (3W/6L).
- Combined: v2 25, v2-act 20 (4W/9L). **Dropped:** the rules hurt slightly.

First Vertex run worked: v2 scored 14/54 there.

## Locator + skill probe, full54 Vertex r1b (2026-10-20, 3 arms, delivered time scale 0.615)
v2 14, v2-locator 12 (2W/4L), v2-skillprobe 8 (1W/7L, p=0.07).
- **Locator:** the skill ran in 34/54 traces and locate output appeared in 32. It reduced calls slightly (25.0 vs 26.6) but solved 2 fewer. **Dropped.**
- **Skill probe:** the skill ran first in 43/54 runs on the bench, so the mechanism works there. The extra turn plus the 7-min cap cost about 6 tasks.
- Since no skill-based bundle shows a gain, the hosted skill-check upload has lost its purpose. Recommend skipping it to save the slot.

## Temperature screen, full54 Vertex (2026-10-20, 3 arms, delivered time scale 0.644)
v2 (T0.2) 12, v2-t10 (T1.0, top_k 64) 12 (4W/4L) but 7% slower (4.94 vs 4.62 min/task, more cap hits), v2-t04 (T0.4, top_k 64) 9 (3W/6L). **No gain; dropped.** Forum ablation (+3/129) not reproduced under scorer-pressure timing.
v2 full54 so far across 4 runs: 11, 14, 14, 12 (mean 12.75/54, about 0.236).

## LoRA RFT on v2 (rft_v2_r32 epoch 2), full54 Vertex r1 + r2 (2026-10-21, 2 arms, delivered hosted-equivalent time scale ~0.49)
Trained on 303 rows of v2's own resolved trajectories (W4A16 base, r32/a64, 2 epochs, 4.7 h on a Colab G4). Val loss 0.132 → 0.101 → 0.097.
- r1: v2 8, rft 9 (2W/1L). r2: v2 12, rft 6 (1W/7L, p=0.07).
- Combined: v2 20, rft 15 (3W/8L). Timeouts 66 vs 82; calls 22.3 vs 19.6 per task.
- Same mechanism as v5l: the adapter takes about 12% fewer calls, but each call is slower, so more tasks hit the cap. **Dropped.**
- Both runs measured per-call latency 1.25× the reference (hosted-equivalent scale ~0.49 instead of 0.61), so both arms ran under heavier time pressure than intended. That is why v2 got only 8 in r1.
- Infra notes: r2 shows JOB_STATE_CANCELLED at the 6.0 h hard cap, but all 54×2 rows returned (the evidence is final); r1 SUCCEEDED. The serving probe in training hit OOM on prompt logprobs (base model too), a probe bug, not an adapter fault.
- Cost: about $29–33 for both runs. Vertex total is now ~$111–123 of the $175 cap.
