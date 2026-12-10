# Kaggle 4×L4 replicate: v2-c32 vs v2, full54 (2026-10-24). NOT LAUNCHED.

**Purpose.** A third paired replicate for the c32 screen, at $0. The two Vertex runs disagree sharply at the interim peek (r1 −1, r2 +6 at 23 tasks).

## Kernel

- New private kernel `raydestar/gemma-c32-bench-l4`, a copy of the reviewed `gemma-heldout-bench-l4`: offline runtime, competition attached, internet off, 4×L4.
- The only code change is an explicit `TIME_SCALE_L4 = 0.85`. The queue's static 0.61 is the A100-40 calibration, and Kaggle does not run launch.py's per-GPU selector.
- Basis for 0.85: R7 measured the two-arm L4 bench at 1.40× the A100 bench per task (budget-fit 5.20 vs 3.71 min), and 0.61 × 1.40 ≈ 0.85. **This is an estimate.** The run's per-call latency checks it afterwards.
- Inputs:
  - `raydestar/gemma-day-20261014` at its current version (the c32 stage: same tasks, bundles and bench files as the Vertex runs);
  - `gemma-heldout`, the competition wheelhouse, the offline wheels and the model.
- CPU check `cpu_check.py`: **8/8 PASS**.
  - The offline runtime pin matches.
  - Dataset hashes match.
  - The bench files compile.
  - The queue fits the session.
  - The metadata is identical to the reviewed kernel apart from its id.
  - The only code change is the time-scale override.

## Cost

| Item | Estimate |
|---|---|
| Session | ~4.5–5 h (6.8-min per-task cap, worst-case agent time 6.1 h, plus ~15 min setup) |
| Kaggle GPU quota | ~9–12 quota-hours (4×L4 counts at about 2×) of ~29 left this week, which resets Sat 00:00 UTC |
| Money | $0 |
| PC | not needed (runs server-side) |

## How it is read

- Paired v2-c32 vs v2 on the same 54 tasks, scored separately from the Vertex pair. The two engines' calibrations differ, so the result is reported as a third replicate, not pooled blindly.
- The fixed rules in `../PROPOSAL.md` apply to the 2 Vertex runs. This run adds weight only:
  - If the Vertex result is inconclusive (+1/+2), this run replaces the "one more run when Colab renews" step.
  - If Vertex says advance or park, this run is a check on that call.

## Launch (after owner OK)

1. `kaggle kernels push -p eval/dev-loop/20261024-c32/kaggle-l4/kernel`.
2. Background poll, then `kaggle kernels output raydestar/gemma-c32-bench-l4 -p eval/dev-loop/20261024-c32/kaggle-l4/out-v1`.
