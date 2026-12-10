# Operating-point grid: runs 1–4, staged 11 Nov 2026 (Claude Fable 5.2)

Built and CPU-checked. **Nothing is published, pushed or run.** The Kaggle GPU quota resets **Sat 14 Nov 00:00 UTC (Fri 13 Nov 5:00 PM MST)**. Plan: [PLAN_2026-11-09.md](../../../research/plan-20261109/PLAN_2026-11-09.md) (owner, 9 Nov: "Approved."); run order as revised in [EXTERNAL_EVIDENCE_2026-11-10.md](../../../research/plan-20261109/EXTERNAL_EVIDENCE_2026-11-10.md).

## The runs

Each run is two grid cells on the 23-task screen panel, both arms at once, on Kaggle 4×L4 at time scale 0.75. Every cell is v2-reads60 with only its thinking budget and call cap changed. There is no anchor arm; the anchor's six earlier runs on this panel are the reference.

| Run | Folder | Kernel | Cells (thinking × calls) |
|---|---|---|---|
| 1 | `run1/` | `raydestar/gemma-grid-run1-l4` | `v2r-t2048-c32` (2,048 × 32), `v2r-t0-c60` (off × 60) |
| 2 | `run2/` | `raydestar/gemma-grid-run2-l4` | `v2r-t512-c44` (512 × 44), `v2r-t2048-c44` (2,048 × 44) |
| 3 | `run3/` | `raydestar/gemma-grid-run3-l4` | `v2r-t1024-c44` (1,024 × 44), `v2r-t0-c44` (off × 44) |
| 4 | `run4/` | `raydestar/gemma-grid-run4-l4` | `v2r-t512-c60` (512 × 60), `v2r-t1024-c60` (1,024 × 60) |

- **Cost per run:** expected 4.5–5.3 quota-hours (a session of 135–160 min); at most about 6.2 (cap 185 min). Runs 1–4: expected 18–21, at most about 25, of the week's 30.
- **Why the cap is 185 min, not the earlier screens' 165:** those sessions took 133–138 min. A session is the sum over tasks of the slower arm, plus about 10 min. A cell with more calls can run every task to the scaled 6-minute time cap, which comes to about 165 min. A run cut off by its cap is wasted.
- **`v2r-t2048-c32` is the sixteenth bundle,** added 11 Nov (`eval/packages/v2r-t2048-c32-20261111`, archive `4a038097…`). The fifteen bundles of 9 Nov are unchanged.
- The three "thoughts not carried" bundles stay built and are in none of these runs.

## Checks (CPU only)

| Check | Result |
|---|---|
| [`cpu_check.py`](cpu_check.py): all sixteen bundles on the real harness in WSL, scripted fake model | **112/112** (run `cpu-check-20261110T170352`; 105 for the fifteen earlier bundles, 7 for the new one) |
| [`stage_check.py`](stage_check.py): the four staged folders | **26/26** ([`stage-check.json`](stage-check.json)) |
| [`readout_check.py`](readout_check.py): the readout rule | **14/14** ([`readout-check.json`](readout-check.json)) |

`stage_check.py` confirms, for each run: the two cells are byte-identical to their packaged archives; the 23 tasks are those of the finished v2-reads60 screen, in order; every other dataset file equals that reviewed screen's, with `launch.py` differing only in its label and evidence dataset; the kernel differs from the reviewed screen kernel in its first line only.

## Launch (one run at a time, in order)

All runs read the bench dataset `raydestar/gemma-day-20261014`, and a kernel mounts whichever version is latest when it starts. **Never publish the next version until the previous kernel shows COMPLETE.**

1. Check the live quota. Do not start a run when less than 6.2 quota-hours are left; never shrink the panel to fit.
2. `python -I eval/dev-loop/20261109-grid/stage_check.py` must end ALL PASS.
3. Publish the run's dataset with an absolute path: `kaggle datasets version -p "<workspace>\eval\dev-loop\20261109-grid\run<N>\dataset" -m "<label>"`. Wait for `ready`. Download `queue.json` and `members.json` and `cmp` them with the staged copies.
4. `kaggle kernels push -p "<workspace>\eval\dev-loop\20261109-grid\run<N>\kernel"`. Watch until RUNNING, then COMPLETE.
5. `kaggle kernels output raydestar/gemma-grid-run<N>-l4 -p eval/dev-loop/20261109-grid/run<N>/out-v1`.
6. Read out every finished run together: `python -I eval/dev-loop/20261109-grid/readout_grid.py <run root> [...]`, where a run root is `eval/dev-loop/20261109-grid/run<N>/out-v1/<kaggle-l4-…>/working/full54`.
7. One row per run in the STATUS dev-loop log, failures and infrastructure errors included. No automatic retry.

**Or steps 1–5 for all four runs in one command** (added 11 Nov), each run started only after the previous one ends COMPLETE:

`.venv-kaggle/Scripts/python.exe -I eval/dev-loop/launch_l4.py --check "python -I eval/dev-loop/20261109-grid/stage_check.py" eval/dev-loop/20261109-grid/run1 eval/dev-loop/20261109-grid/run2 eval/dev-loop/20261109-grid/run3 eval/dev-loop/20261109-grid/run4`

[`launch_l4.py`](../launch_l4.py) checks quota (at least 2.0 × (cap + 8 min) = 6.43 quota-hours per run, slightly stricter than step 1), that none of our kernels is running, and the stage check; then it publishes, verifies the published `queue.json` and `members.json` byte for byte, pushes, watches, and fetches into `run<N>/out-v<version>`, logging each step to `run<N>/launch-log.json`. Anything unexpected stops the chain; there is no retry. `--dry-run` stops before publishing; `--resume <run>` watches and fetches a run it already pushed. Tested 11 Nov: the quota stop, the running-kernel stop and the stage-check gate (pass and fail) on live state. Watch and fetch worked on the E4B run of 11 Nov (COMPLETE seen within 2 min, output fetched into `out-v1`, run root found). Publish and push are the runbook's own commands, not yet run through this helper.

## Confirmation pairs (21 Nov week)

For the top CANDIDATE only, two 23-task pairs against v2-reads60 (plan, "Promotion"):

1. `python eval/dev-loop/20261109-grid/stage_confirm.py <cell>` stages `confirm-<cell>/` (arms v2-reads60 and the cell, cap 185/190, kernel `raydestar/gemma-confirm-<cell>-l4`) and checks it: **8 checks** (both arms byte-identical to their archives, the 23-task panel, config, members, common files, kernel line 1 only, label unique, cell valid). Dry run 11 Nov in a scratch folder: 8/8 for `v2r-t2048-c32` and for `v2r-t0-c60`; one changed byte in a bundle file fails two checks, as it should.
2. Pair 1: `launch_l4.py --check "python eval/dev-loop/20261109-grid/stage_confirm.py <cell> --check-only" eval/dev-loop/20261109-grid/confirm-<cell>`, which fetches into `out-v1`.
3. Read pair 1: `python -I eval/dev-loop/20261109-grid/readout_confirm.py <cell> <pair 1 root>`. Net ≤ −3 is PARK and pair 2 does not run.
4. Pair 2: the same launch command again (kernel version 2, `out-v2`; the dataset is republished because another run may have published since). Then the readout with both roots.

[`readout_confirm.py`](readout_confirm.py) applies the existing 23-task screen rule unchanged, with v2-reads60 as control: pooled ≥ +3 ADVANCE, +1/+2 HOLD (a third pair only on the owner's word), ≤ 0 PARK; a positive label must hold without flagged tasks. `--selftest` reproduces the finished reads60 screen through the same code (pooled +6, ADVANCE, duration ratio 0.9931): **6/6** ([`readout-confirm-check.json`](readout-confirm-check.json)). ADVANCE lets the cell go on the daily upload slot from about 22 Nov, on the owner's word naming the archive.

## Readout rule (fixed 11 Nov, before any grid run)

Per cell, in this order:
1. episodes with no successful source edit, of 23;
2. solves, of 23;
3. summed duration against the anchor's mean (115.95 min).

**Reference: the six anchor-class arms already run on this panel** (same hardware, same time scale; `python -I eval/dev-loop/20261109-grid/readout_grid.py` prints it):

| Arm | No edit | Solved | Minutes | Time-cap hits | Episodes with a refused call |
|---|---|---|---|---|---|
| v2 | 12 | 10 | 123.4 | 9 | 6 |
| v2 | 6 | 15 | 119.6 | 5 | 5 |
| v2 | 12 | 9 | 118.6 | 7 | 7 |
| v2 | 7 | 11 | 114.9 | 6 | 6 |
| v2-reads60 | 8 | 11 | 112.7 | 10 | 4 |
| v2-reads60 | 4 | 15 | 119.2 | 5 | 4 |

Fewest no-edit episodes 4; most solves 15; mean solves 11.8.

- **CANDIDATE** for the 21 Nov confirmation pairs: the arm is complete, its duration is at most the anchor's mean, and either
  - it has fewer than 4 no-edit episodes and at least 12 solves, or
  - it solves 16 or more.
- **SLOW:** the same, but longer than the anchor's mean. It is not hosted-safe as built. It is recorded as a lead for a shorter time cap, which would be a new cell needing its own run.
- **FLAT:** any other complete arm.
- **INCOMPLETE:** a missing or infrastructure row. The arm is not ranked and not rerun automatically.
- Candidates rank by fewest no-edit episodes, then most solves, then shortest duration. The top one gets the two 23-task pairs against the anchor in the 21 Nov week, under the existing screen rule (pooled ≥ +3 ADVANCE).
- If runs 1–4 give no candidate, the grid is flat at these settings, and the report says so.

**What this cannot show.** One arm on 23 tasks is one draw: the six reference arms range from 9 to 15 solves on identical or near-identical settings. A label chooses what gets the paired runs and is not evidence of improvement. An arm's duration also depends on its partner, because the two arms share the GPUs; the confirmation pairs measure duration properly.
