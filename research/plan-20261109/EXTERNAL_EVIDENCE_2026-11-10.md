# External evidence and the grid run order (10 Nov 2026, Claude Fable 5.2)

An addendum to [`PLAN_2026-11-09.md`](PLAN_2026-11-09.md). The plan itself is left as approved; this records what changed and why.

## 1. What arrived on 10 Nov

**Our own hosted result.** v2-reads60 (e04d2560, ref 58179354) finished the 12-hour wall and scored 0.17 (10 of 58). One run. The owner then moved the daily slot to it ("Yes, reads60 daily").

**A competitor's public notebook** (Mobassir, "Why Your Leaderboard Can't See a 3-Point Gain", published 10 Nov as the companion to a paper-track writeup; read in the built-in browser, numbers from its rendered tables). Same harness and model. Their base is the Budget-Fit bundle (v2's ancestor) plus their own prompt rules, 28 calls, 8 minutes. Their tasks are public third-party ones and much easier than the hidden set (about 50% solved). Each row is one run against one control run on the same tasks:

| Change | Tasks | Solved (change vs control) | Timeouts | Mean seconds per task |
|---|---|---|---|---|
| Thinking budget 2,048 (from 4,096) | 297 | 151 vs 146 | 2 vs 10 | 588 vs 637 (8% faster) |
| Earlier thoughts not re-sent (`include_thoughts: false`) | 122 | 68 vs 74 | 15 vs 3 | 702 vs 589 (19% slower) |
| 30 calls (from 28), plain base | 192 | 106 vs 100 | 12 vs 10 | 689 vs 639 (8% slower) |
| 30 calls (from 28), with their rules | 192 | 109 vs 107 | 6 vs 10 | 640 vs 623 (3% slower) |

Their explanation for the second row: without its earlier thoughts the model works its plan out again on every turn.

## 2. What it means for the grid

- **The "thoughts not carried" row loses its place.** It was run 1's lead cell (`v2r-nc-c32`) on the hope that dropping re-sent thoughts would make c32 fast enough to finish. The one large outside test of that exact setting found it 19% slower with five times the timeouts. That is one run on different tasks, but the direction is the opposite of what the cell needs, and 23 of our tasks cannot overturn 122 of theirs. The three `nc` bundles stay built; none is in runs 1 to 4.
- **Thinking 2,048 looks better than our own single runs said.** We measured 1-3% of time saved and -2 solves on one 20-task screen; they measured 8% saved, far fewer timeouts and level solves on 297 tasks. c32 costs 0-3% of time on our bench and about 3-8% on theirs. So **c32 with thinking 2,048** may pay for its own calls. That cell was not in the grid (it had 2,048 at 28, 44 and 60 calls).
- **More calls alone:** their +3.1 and +1.0 points at 30 calls agree in sign with c32's +16 over six runs, and both of their intervals include zero. Nothing changes.

## 3. Revised run order for the 14 Nov week (same cost: about 4.6 quota-h a run)

| Run | Cells | Why |
|---|---|---|
| 1 | **2,048 x 32 (new cell `v2r-t2048-c32`)**, off x 60 | The nearest thing to an uploadable c32, and the far corner of the trade |
| 2 | 512 x 44, 2,048 x 44 | |
| 3 | 1,024 x 44, off x 44 | |
| 4 | 512 x 60, 1,024 x 60 | |
| later, if quota or the local 4090 allows | 2,048 x 60, off x 28, thinking cuts alone at 28, one `nc` cell as a check on the outside result | |

**To do before 14 Nov:** add `v2r-t2048-c32` to `build_grid.py` (a sixteenth cell), package it, and rerun the harness check for all sixteen.

## 4. Smaller notes from the forum (read 10 Nov)

- **The 0.29 team has published no method.** Its recent comments say that scoring above zero with a LoRA adapter is possible, and that "the real problem right now is to fix a variance somehow". A hint at most.
- **Double-encoded tool results** (thread 744272): fixed by the host in the 30 Sep wheelhouse, with an `edit_file` fallback that retries a match with escapes removed. Our harness copy (swegemma 0.2.11, adk_submission 0.2.13) has it. Not a lever.
- **A team offering a merge** (thread 756607) claims a single mechanism behind failed `edit_file` calls and a one-line prompt fix, undisclosed; their run with it scored lower on the public board. Teaming is the owner's call; they ask for partners who stop submitting, which our daily uploads do not fit.
- **Another paper-track entry** by the author of our reference 7 reran a public 0.24 bundle unchanged and got 0.17 (thread 757588). Not read yet.
