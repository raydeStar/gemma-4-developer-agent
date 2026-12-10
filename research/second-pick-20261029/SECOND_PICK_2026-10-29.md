# What the last five weeks of uploads should be (29 Oct 2026, Claude)

Owner, 29 Oct: "Write it up". The question is how to spend about 28 remaining hosted uploads to maximise our private-board result. The previous plan repeated the leader, c32-7m, whenever no candidate was ready. Model: [`second_pick.py`](second_pick.py) → [`second_pick.json`](second_pick.json), CPU only, reusing the paper's C2 model. **Nothing has been changed.** The queue and Friday's runs are as approved.

## Bottom line

1. **Upload c32 at 8 minutes (`v2-c32`, archive `306cbf42…`) on every free slot, instead of c32-7m repeats.** It is our only bundle with a measured gain: +11 over four paired bench runs, all at hosted-like time pressure. Each upload has about a 30% chance of finishing the wall (80% range 6–58%). Over the remaining slots we expect about 8 completed c32 runs.
2. Weighted over how much I believe its gain, this raises our chance of finishing first on private from about **5% to 7–14%**, and our expected main-board prize from about **$3k to $4–8k**, in a pack of 20 v2-class teams (table in §4). The case holds under every assumption I tested, unless c32's bench gain is pure noise.
3. **Friday:** the staged pair (c32-7m vs v2) now decides little. I suggest spending the quota on **c32 vs v2 ×2** instead. That tests the one claim the policy rests on, with a rule fixed in advance (§5).
4. **Owner decisions needed:** (a) words naming `v2-c32` `306cbf42…` as the queue's repeat archive; (b) Friday, F1/F2/F3 below. The final pick rule (§6) can wait until the end.

## 1. How the final is scored (read 29 Oct on the competition's Overview and Rules pages)

- Score = fraction of hidden tasks whose patch passes; a 12 h limit covers all tasks, including sandbox setup.
- One submission a day, and **up to two selected Final Submissions**. "The potential winner(s) are determined solely by the leaderboard ranking on the Private Leaderboard."
- **Ties go to the submission entered first** (Rules 2.b). Our runs are later than the leading teams' 0.24s, so we lose most ties. The model reports both even ties and all ties lost.
- Main-board prizes: $37k, $18k, $10k. The $10k small-model (E2B/E4B) bonus needs one of the two picks. The owner decided on 24 Oct to keep both picks on the main board; that is unchanged.
- From our own record:
  - each run scores public and private together;
  - a timed-out run has no score;
  - we already hold two completed, selectable runs: v2 57671612 (11/58) and c32-7m 57711443 (9/58).

  So **no remaining upload has to be a "safe" one.**

## 2. c32's chance of finishing the wall

A probit fit of every hosted finish and timeout against the bundle's bench time vs v2. Bench ratios carry their own error (FRONTIER_2026-10-26 §A1, plus 57671612 and 57711443).

| | Main fit | Without the 3 skill bundles | Without the author's v2 run |
|---|---|---|---|
| Cliff, in v2 bench-time units (median, 80%) | 0.99 [0.95, 1.03] | 1.02 | 0.97 |
| **c32: P(finish), one upload** | **0.30** [0.06, 0.58] | 0.42 | 0.23 |
| c32: P(≥ 1 finish) in 2 / 4 / 8 uploads | 0.48 / 0.66 / 0.81 | 0.60 / 0.74 / 0.83 | 0.38 / 0.55 / 0.70 |
| c32: P(≥ 2 finishes) in 4 / 8 uploads | 0.36 / 0.62 | 0.52 / 0.72 | 0.26 / 0.48 |
| c32-7m: P(finish), one upload | 0.78 | 0.91 | 0.72 |

Each further c32 timeout lowers the next upload's chance only slowly: 0.25, 0.21, 0.18 and 0.16 after one to four more. At a fixed 0.2 (the lowest I simulated), c32 on every slot still beats leader repeats comfortably, about 3.5× when c32's gain is +2. So I propose no stop rule on timeouts alone. The real exit is Friday's test, if c32's gain turns out to be noise.

## 3. c32's gain, on bench and on hosted

- **Correction to what I told you on 28 Oct:** c32's four runs were *not* at a lenient time scale. Their hosted-equivalent scales were 0.61, 0.61, 0.69 and 0.60. The "0.75" I quoted was the L4 setting, which works out to about 0.60 hosted. So the gain was already measured under hosted-like pressure (`eval/dev-loop/20261024-c32/READOUT_2026-10-24.md`).
- **Nets:** −3, +8, +3, +3 = **+11** (20 wins, 9 losses); the fourth run was 16 tasks. Half of the wins in the first three runs (7 of 14) used calls 29–32, which v2 doesn't have, so there is a mechanism.
- **Shrinkage.** Sixteen other v2 variants came out level or negative, so I shrink the +2.75 a run toward zero. My weights for c32's true bench effect per 54 tasks: **0 (no gain) 30%, +1 30%, +2 30%, +2.75 10%**, a mean of about +1.2. This is judgement, stated before any new result.
- **On hosted** the model applies the same logit shift to the harder hosted tasks. A bench +1 / +2 / +2.75 per 54 becomes **+0.9 / +1.9 / +2.6 private tasks** out of 62.

## 4. The tournament

We and a pack of *n* v2-class teams, each with *M* completed runs, pick two runs by public score; the final is the better private score of the two. Public and private share run-level luck τ (C2's sensitivity parameter), so picking the best public run buys some private score when τ > 0. The public board's shape favours a small τ: C2's board check is already too fat at τ = 0, and worse at 0.25 or 0.5.

Policies for our 28 remaining slots (after pending 57749966):

| Policy | Completed runs at the end | c32 runs banked |
|---|---|---|
| **A**: leader repeats (c32-7m), today's plan | ≈ 25 | 0 |
| **B1 / B2**: c32 until 1 / 2 complete, then repeats | ≈ 21 / 19 | 0.9 / 1.8 |
| **D**: c32 on every slot | ≈ 11 | 8.5 |

When choosing our two picks, the model believes c32 is +1.5.

**Weighted over the effect weights in §3, pack of 20 teams × 25 runs** (pack of 50 in brackets):

| τ | Policy | P(first), ties split | P(first), ties lost | P(top 3) | Expected prize, ties split / lost |
|---|---|---|---|---|---|
| 0 | A | 4.7% (1.9%) | 3.0% | 14% | $3.1k / $2.0k |
| 0 | B2 | 14.3% (7.8%) | 10.5% | 31% | $7.7k / $5.9k |
| 0 | **D** | **14.5%** (7.8%) | **10.7%** | 31% | **$7.8k / $6.0k** |
| 0.25 | A | 4.7% (1.9%) | 3.1% | 14% | $3.0k / $2.1k |
| 0.25 | B2 | 8.2% (4.1%) | 5.9% | 21% | $4.8k / $3.6k |
| 0.25 | **D** | **11.0%** (5.8%) | **8.2%** | 26% | **$6.2k / $4.7k** |
| 0.5 | A | 4.7% (1.9%) | 3.3% | 14% | $3.0k / $2.2k |
| 0.5 | B2 | 5.1% (2.1%) | 3.7% | 15% | $3.2k / $2.4k |
| 0.5 | **D** | **7.4%** (3.7%) | **5.6%** | 19% | **$4.3k / $3.4k** |

What the table says:

- **D is never worse than B2 and is better whenever τ > 0.** More completed c32 runs give the public-score pick more to choose from.
- **The cost if c32 has no real gain** (effect 0) is about 1 point of P(first) at τ = 0.25 and 2 points at 0.5, from picking c32 runs on a mistaken belief. Against an effect of +2, D loses only if we are more than about 90% (τ = 0.25) or 75% (τ = 0.5) sure the gain is zero.
- **Pack size and entries move every policy alike**: pack 20×10 or 20×40 change the absolute numbers, not the order.
- **Public board:** D ends with about 11 completed runs, not 25, so our public best probably stays near 0.18 unless a c32 run draws high. The public board pays nothing.

**Limits.**
- The pack is assumed v2-class. A rival with a real gain lowers every row; it doesn't change the order.
- The effect weights are mine.
- The hidden tasks' spread is borrowed from our 54 dev tasks.
- Scorer drift is not modelled.
- The tie rule's worst case assumes we lose every tie, against earlier entries.

## 5. Owner decisions

### (a) Queue: c32 as the repeat archive

- **Change:** in `eval/packages/upload-queue.json`, set `leader` to `"v2-c32"` and add an `archives` entry for it:
  - folder `eval/packages/v2-c32-20261024`;
  - SHA-256 `306cbf423ea82a627edc642056d001b058bebe1ab270aaa7d35261a816ae15f9`;
  - your words as the approval.
- **What it does:** the queue re-reads the file at every step, and a set `leader` overrides the rule. So no code change or restart is needed, and the wall gate (which applies only to candidates) is untouched.
- **Why it needs your words:** this is an explicit exception to the queue's swap rule, because c32 has never finished the wall. It is also the exploratory-exception kind of decision:
  - missing gates: B00 screen and repeat, disjoint validation, promotion gate;
  - cost: about 70% of slots time out;
  - learning question: does a completed c32 run exist, and what does it score?
- **Timing:** 57749966 resolves about 22:15 UTC today to 01:15 UTC tomorrow (4:15–7:15 pm MDT). With your words before then, tonight's slot goes to c32. Otherwise it goes to c32-7m repeat 2 and c32 starts the next day.
- **Leaving it:** if you'd rather keep a c32-7m repeat on some days (for example to keep the public board moving), say how often. The model values those repeats at close to nothing.

### (b) Friday's 30 quota-h

| Option | What runs | Cost | What it decides |
|---|---|---|---|
| F1 (approved) | c32-7m vs v2, full54 ×2 | ≈ 22 quota-h | Which of two v2-class bundles to repeat. Under D, almost nothing. |
| **F2 (suggested)** | **c32 vs v2, full54 ×2**, same L4 kernel and setting (hosted-equivalent ≈ 0.60) | ≈ 23 quota-h (cap ≈ 27) | Whether c32's gain survives two more independent runs: the claim D and the pick rule rest on. |
| F3 | F1 on Kaggle; F2 on Vertex | F1 as approved, plus ≈ $30 | Both, at a cash cost. |

**F2's rule, fixed now.** Pooled net of the two new runs:

| Pooled net | Action |
|---|---|
| ≥ +3 | Keep D; picks favour c32 (§6). |
| −2 to +2 | Keep D. The six-run total is still positive. |
| ≤ −3 | Recommend reverting the queue to leader repeats, with picks by public score. c32's earlier gain is then most likely noise. |

**Building F2:** copy `eval/dev-loop/20261030-friday/confirm-full54-c327m-vs-v2/`, swap c32-7m for c32, and CPU-check it. About an hour, CPU only, done before Friday 6 pm. The v24 time check runs only if quota is left.

## 6. Final pick rule (a proposal; the selection is yours on 1–2 Dec)

**If at least one c32 run has completed, and F2 (if run) is not ≤ −3:**
- pick c32 runs first, best public score first;
- fill the remaining pick with the best public run of any bundle.

**Otherwise:** pick the two best public runs.

In the model this is close to the expected-private-score pick for every τ. A c32 run's expected gain (≈ 1–2 private tasks) outweighs what a few public tasks reveal about luck.

## 7. Research and other AIs

- **Briefs for Codex and Gemini** are in `research/ai-briefs-20261029/`, with commands given in chat on 29 Oct:
  - an unanchored strategy critique (told not to open this folder);
  - solve-side candidate generation, including one time-saving change that could let c32-class gains fit the wall.
- **Checked today:** two final picks, private-only ranking, ties to the earlier entry, and the prize table.
- **Not checked:** whether the hosted scorer has slowed since 27 Oct. 57749966's runtime will add one data point.

## Addendum, 29 Oct 12:35 MDT: decision (a) made

The owner approved (a): "Switch to c32", then, after a walk-through of the public/private boards and the expected-prize figures, "yes -- i want to increase my chances at winning as much as possible, and im wiling to pivot at any moment to achieve highest chance at a win.  youre approved." The queue's `leader` is now `v2-c32` (`306cbf42…`), recorded in `eval/packages/upload-queue.json` (`leader_changes`) and the queue ledger. The text above is unchanged as written before the decision. Friday (b) is still open.

## Addendum, 29 Oct 13:20 MDT: decision (b) made

The owner chose F2: "c32 vs v2 ×2". Staged as `eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2/`, with the §5b rule implemented as `readout_friday.py confirm-c32` and a prediction locked before any run (runbook README, section "Owner decision, 29 Oct").
