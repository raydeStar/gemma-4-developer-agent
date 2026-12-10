# c32-lean vs v2, swing15, Kaggle 4×L4 (2026-10-25)

**Question.** Do v2-tidy's three prompt lines, the wall offset uploaded as hosted 57639992, keep c32's solve gain?

**Setup.**
- Dataset `raydestar/gemma-day-20261014`, new version staged by `prepare_screen.py` (`swing15-c32lean-vs-v2-kaggle/`): bundles `ext-budgetaware-v2` and `v2-c32-lean`.
- The c32-lean bytes are identical to the uploaded archive 750a0868….
- **Tasks: swing15**, meaning swing16 without marshmallow_1524. The staging tool refuses exposure-flagged tasks in screen lists, and that guard was respected. This is a one-task difference from c32's run 4.
- Kernel `raydestar/gemma-c32lean-swing15-l4` at time scale 0.75: the reviewed replicate kernel with only the scale changed. CPU check 8/8.
- Expected cost ≈ 3.5 quota-hours, $0.

**Reading, fixed before the result.** One run (paired net SD ≈ 2.1) can only catch a large loss.

| c32-lean net vs v2 | Reading |
|---|---|
| ≥ 0 | The lines are not visibly harmful. c32-lean stays the working candidate, pending its hosted finish (57639992). |
| −1 or −2 | Inconclusive. Repeat when quota allows. |
| ≤ −3 | The lines probably cost c32's gain. Repeat once before concluding. If confirmed, find another wall offset, e.g. a 7.5-min cap. |

Also reported: mean task time against v2, the delivered hosted-equivalent time scale, and whether c32-lean stops after BudgetExceeded.

## Result (2026-10-25 ~16:35 MDT): `kaggle-l4/out-v1/`

**Run.** 105 min session, 30/30 rows. 1 flagged row: v2's pydicom_1000, pytest exit 2. Delivered hosted-equivalent time scale 0.59.

| | v2 | c32-lean | Net (W/L) | Mean task time | Cap hits |
|---|---|---|---|---|---|
| swing15 | 4 | 5 | **+1** (4/3) | **−2.1%** | 10 → 9 |

- Wins: pvlib_1707, pydicom_1000 (the flagged row), pydicom_800, sqlfluff_4151.
- Losses: pvlib_1165, pvlib_1349, sqlfluff_4834.
- Sensitivity excluding the flagged task: **0**.
- Post-budget calls: 6 in each arm (4 tasks each). The stop line made no visible difference at these counts.

**Reading (fixed in advance): net ≥ 0, so the lines are not visibly harmful.** c32-lean stays the working candidate, pending its hosted finish (57639992).
- One swing run cannot tell whether c32-lean keeps all of c32's ~+2.75. This run is consistent with keeping some of it, or none.
- Bench time is −2.1% against v2, in the direction the wall offset needs.

**Cost.** ≈ 3.5 quota-hours; Kaggle this week ≈ 19 of 30. $0.
