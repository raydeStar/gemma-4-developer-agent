# Candidate shortlist for the week of 7 Nov, 1 Nov 2026 (Claude)

Owner, 1 Nov: "Yes, build shortlist" (for next week's spare quota while the paper reviews run). CPU and reading only. Every trace number below comes from [`shortlist_measure.py`](shortlist_measure.py) → [`shortlist_measure.json`](shortlist_measure.json): 485 traced v2 and c32 episodes, metadata only, excluded tasks dropped.

## 1. The slot

Next week's 30 quota-h, after the runs already committed:

| Run | Expected quota-h | Cap |
|---|---|---|
| F2 run 2 (c32 vs v2, full54) | ≈ 11.5 | ≈ 13.8 |
| T1 (v2-shell) pair 2 | ≈ 4.8 | ≈ 5.7 |
| **Left for one candidate** | **≈ 13.7** | ≈ 10.5 if both hit their caps |

That is room for one candidate's two 23-task pairs (≈ 4.8 h each), or for a third F2 run (≈ 11.5 h). It is not room for both.

## 2. What the traces add

Earlier work had already closed most levers. Twenty v2 variants had been run, and FRONTIER_2026-10-26 had accounted for time and tokens. Four facts are new this weekend:

1. **What fills the context.** Context growth per step is 57% tool output, 31% earlier thoughts, 7% call arguments and 5% fixed overhead. Each costs about 0.31 tokens per character.
   - Earlier thoughts are re-sent on every turn. The only setting that drops them, `include_thoughts: false`, turns thinking off altogether (`official/src/adk_submission/adk_submission/resolvers/generation.py` lines 92–93). It tested worse in October (v4-nothoughts, 21 vs 26 of 46).
2. **`read_file` makes up 73% of tool output.**
   - 78% of reads give both a start and an end line (median span 31 lines), as v2's prompt asks.
   - The other 22% give no end line. They return up to 150 lines (mean ≈ 4,800 characters) and account for **45% of all read text**.
3. **Compaction is where those reads cost time.** Compaction takes 8–13% of agent time, at about 28 s per event (FRONTIER §C2). Bucket g in the October failure taxonomy (no edit, three or more re-reads after a compaction) holds 20% of v2's failures.
   - Replaying the uncompacted growth path with the 22% open-ended reads cut to a normal ranged read:
     - compactions fall from 1.44 to 1.18 per episode;
     - the first compaction moves from 51% to 61% of the way through an episode.
   - This assumes full compliance and no extra calls.
   - Within a task, episodes that read less solve 9 points more often (16 tasks). That is a correlation, not a test.
4. **There are no free calls to find.**
   - Not one of 12,925 steps carried two tool calls.
   - Uncounted tools (`submit_patch`, `get_status`) carry no information.
   - The harness checks the call cap only between model replies (hosted 0.2.11 wheel, `scratch/sweg211/new/swegemma/harness/agent_runner.py` 932–945). The post-cap tail is therefore the model making refused calls until it replies in plain text, and no setting shortens it. `max_turns` was ruled out in FRONTIER §B5.

## 3. Grades

The grading weighs evidence × size of the target × whether the model will follow it × cost. All ideas are graded together, on the v2 base, one change each.

| # | Candidate (one change to v2) | Target, sized | For | Against | Expected per 54 | Grade |
|---|---|---|---|---|---|---|
| 1 | **v2-reads60**: one HARD LIMITS line: every `read_file` call gives both line numbers, at most 60 lines apart | The 22% open-ended reads (45% of read text); compactions 1.44 → ≈ 1.2 per episode; bucket g | A static format rule on a tool argument, the class the model follows (`timeout` prefix 84%, graph-tool ban 100%). The model already follows the softer version for 78% of reads. Its activation is directly checkable | The time saving is ≈ 2% at full compliance, too little to fund c32 (it needs 5–8%). Narrower reads may cost an extra search call. No v2 prompt change has helped yet | 0 (80%: −3 to +3); time −1 to −3% | **C+** |
| 2 | v2-noprecheck: no Python (`python -c`, scripts) before the first source edit | 1.7 such calls per v2 episode, 59% of episodes; within-task −14 points for episodes that do it (9 tasks) | Frees about 40% of what c32's four extra calls bought, with no added time. Aims at the largest failure bucket (no edit by the cap, 34%) | Two direct misses on this habit: v2-act's "never prototype with python -c" (70% vs 72% control) and T1's no-`python -c`-edits rule (33 of 43 writes used it). The correlation is probably confusion, not cause | 0 (−4 to +3) | **C** |
| 3 | c30: 30 calls, 8 min | Half of c32's gain at half its time cost | The only positive lever | Truncation gives −1 / +1 at −2.1% (FRONTIER §B1–B2), and the budget warning moves to call 20. c32 is 0 for 3 on the wall at ≈ 1.00–1.03 of v2's bench time, and c30 would sit about halfway between it and v2, so it is not safe either | −1 to +1; time ≈ +1.5% | **C−** |
| 4 | v2 with only the six core tools (graph schemas removed) | Prompt length | Idris v24 uses six tools | The schemas sit in the cached prefix; the graph-tool ban is already followed 990/990. Nothing to move | ≈ 0 | **D+** |
| 5 | `timeout_seconds` 240 → 90 | Hung commands | Insurance on hidden repos | It would have changed 0 of 12,123 v2 calls (FRONTIER §D) | 0 | **D** |
| — | Thoughts out of context, thinking caps, act-first, sampling, `max_turns`, sub-agents, skills, LoRA, 12B, E4B | — | — | Measured and closed or shelved (CANDIDATE_GRADES_2026-10-27, SYNTHESIS_2026-10-30, this file §2) | — | Parked |

**Nothing grades above C+.** None of these closes the gap to a 0.29 leader. On free quota, the case for #1 is cheap learning. If it activates, it gives a new §5 data point for the paper, a small time donor, and a test of whether delaying compaction reduces re-read spirals.

## 4. The alternative: a third F2 run

A third c32 vs v2 full54 run (≈ 11.5 h) would sharpen the estimate behind the paper's main lever claim and the final-pick rule.
- c32's history so far: −3, +8, +3, +3, +1, plus F2 run 2.
- If we want it, decide **before** F2 run 2 reports. Adding runs after seeing a result is optional stopping.
- It cannot change the picks while no c32 run has finished the wall.

## 5. Recommendation

Build v2-reads60 and run its first pair after F2 run 2 and T1 pair 2. Run pair 2 if pair 1 is not ≤ −3, quota permitting. Otherwise pair 2 waits for the 14 Nov reset.
- **Build:** CPU only, about an hour. Copy v2, add the one line, run the bundle admission and parser checks, and stage it like T1 (`info23-v2-reads60-vs-v2/`).
- **Readout:** the existing info23 rule.
  - ADVANCE needs pooled ≥ +3. HOLD is +1/+2. PARK is ≤ 0, with a stop after pair 1 at ≤ −3.
  - A DONOR label applies only if pooled duration ≤ 0.92 with net ≥ 0, which is very unlikely here.

**The exact line**, added to HARD LIMITS after the full-suite line:

```text
- Never call `read_file` without both `start_line` and `end_line`, and never ask for more than 60 lines. Find line numbers first with `git grep -n` or `grep -n`.
```

**Prediction, locked before any build or run:**

| | Predicted |
|---|---|
| Pooled net over two 23-task pairs | 0 (80%: −4 to +4) |
| Verdict | ADVANCE 15%, HOLD 25%, PARK 60% (stop after pair 1: 15%) |
| Duration ratio vs v2 | 0.98 (80%: 0.94–1.02) |
| Open-ended `read_file` share | ≤ 8% (v2 ≈ 22%) |
| Compactions per episode vs the paired v2 arm | −10% to −20% |
| Reads per episode vs the paired v2 arm | +0 to +1 |

If the open-ended share stays above 15%, the rule did not activate. The result is then a §5 data point, not a test of the mechanism.

Nothing is built or launched. Running it needs the owner's word.
