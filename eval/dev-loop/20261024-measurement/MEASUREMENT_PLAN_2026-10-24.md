# Measurement power and screening design (2026-10-24, CPU only)

`collect.py` → `outcomes.json`; `power.py` → `power.json`.
- Data: per-task resolved flags and durations from the 8 scorer-pressure full54 v2 runs and the 2 v2-c32 runs.
- No hidden tests, gold patches or model calls.

## The noise, measured

| Quantity | Value |
|---|---|
| v2 totals (8 runs) | 12, 11, 14, 14, 14, 12, 13, 10 (mean **12.5**) |
| Observed SD of a run total | **1.51** |
| Per-task Bernoulli model SD | 1.77 (slightly conservative; no extra run-level variance needed) |
| SD of a **paired net** (candidate − v2) per full54 run | **2.14** |
| Tasks v2 solved in some but not all 8 runs ("swing") | 15 |
| Solved in all 8 | 5 |
| Solved in none | 34 (c32 solved one of these: marshmallow_1702) |

All run-to-run variance sits on the 15 swing tasks.

## Runs needed for 80% power (one-sided z test on the summed paired net)

The treatment is a logit shift on swing tasks, sized to the stated gain per full54 run.

| True gain per run | full54: α=0.10 | full54: α=0.05 | swing panel: α=0.10 | swing panel: α=0.05 |
|---|---|---|---|---|
| +1.0 | 28 | 38 | 28 | 38 |
| **+1.5** | **13** | 17 | **12** | 17 |
| +2.0 | 7 | 11 | 7 | 10 |
| +2.5 | 5 | 7 | 5 | 6 |
| +3.0 | 3 | 5 | 3 | 5 |

**Cost per paired run:**

| Design | A100-40 time | Vertex | Colab A100 | Kaggle 4×L4 |
|---|---|---|---|---|
| full54 | 4.38 h | ~$12–14 | ~30 CU | ~5–6 h session |
| **swing16** (15 swing tasks + marshmallow_1702) | **1.64 h** | ~$4.5–5 | ~11 CU | ~2.3 h session, ≈ 4.6 quota-h |

The swing panel gives the same power per run at **~37% of the cost**. Its blind spot: it cannot see a candidate that newly unlocks one of the 34 never-solved tasks. So keep one full54 run per candidate as a regression and unlock check.

## What today's c32 data supports

- Paired nets: −3 and +8, mean **+2.5 per run**, SE 1.51 under v2's noise, 90% CI **[0.0, +5.0]**.
- **Caveat.** c32's own totals (10, 18) spread far more than any v2 pair; the gap between the two nets is about 3.6 SD under v2's noise. Either c32 is more volatile than v2 (plausible, since extra calls interact with the time cap), or run 1 was unusual despite identical delivered speed. Its real uncertainty is wider than this CI.
- The clean call-29 rescue appears in 1 of 22 opportunities (c32 readout addendum). A true gain nearer +1.5 is as plausible as +2.5.

## Plan

1. **Screen on swing16, confirm on full54.** Paired arms, scorer-pressure time scale, as now.
2. **Settle c32 with a sequential rule (fixed now, before more data).** Accumulate paired swing16 runs, on top of the 2 Vertex runs and the Kaggle replicate.
   - After each run, compute z = Σnet / (2.14·√runs). Swing runs count at the same per-run SD, because all variance is on swing tasks.
   - **Stop and accept** at z ≥ 2.0 with at least 4 runs.
   - **Stop and drop** at z ≤ 0 after 6 runs.
   - **Cap at 12 runs.** At the cap, decide on mechanism and hosted signal.
3. **Use the hosted uploads as independent readings.** Each daily upload is one unpaired reading on 58 tasks with SD ≈ 1.5 tasks. Average across uploads of the same bundle, and compare with the v2 anchor upload.
4. **Compute.**
   - Kaggle 4×L4: about 6 swing16 runs a week (free), on the scorer's hardware but time-scale-estimated at 0.85.
   - Colab after ~10 Nov: about 11 CU per run.
   - Vertex has $11.79 left: two swing16 runs at most.
   - At ~1 run a day, 12 runs fit by mid-November.
5. **One candidate at a time.** New ideas stack on whichever arm is ahead, and each needs its own run budget. So only ideas with a prior of about +2 or more are worth screening; anything smaller cannot be resolved in time.

## Next step to prepare (not launched)

Stage `swing16` paired c32 vs v2 for the Kaggle 4×L4 kernel. It reuses `kaggle-l4/` with a 16-task queue.
