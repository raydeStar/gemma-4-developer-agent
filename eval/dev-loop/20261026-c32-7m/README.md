# v2-c32-7m: built and CPU-checked (2026-10-26, Claude)

Owner OK 2026-10-26: build `c32-7m` with CPU checks for this week's screen. Plan: [`research/r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md`](../../../research/r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md) §10.

## Candidate

| | |
|---|---|
| Bundle | `submissions/v2-c32-7m/`: frozen `v2-c32` with `max_time_minutes: 8 → 7`. Nothing else changes; the prompt still says 28 calls / 8 minutes, as in c32 |
| Archive | `eval/packages/v2-c32-7m-20261026/submission.zip`, SHA-256 `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d` (5 files) |
| Parent | `v2-c32`, archive `306cbf42…f9` (hosted 57605562: exceeded runtime) |
| Uploaded 2026-10-27 | Hosted 57711443, after the v2 anchor finished (see "Hosted" at the end) |

## CPU admission: 6/6 PASS ([`cpu-check-20261026T095748/cpu-check.json`](cpu-check-20261026T095748/cpu-check.json))

Real swegemma/ADK harness in WSL, subprocess sandbox, scripted fake model (34 echo calls, then a final message). No inference, no Docker.

| Check | Result |
|---|---|
| Only `max_time_minutes` differs; agent, sampling and prompt byte-identical to v2-c32 | PASS |
| Packaged archive = bundle files = `package.json` | PASS |
| Parser-safe | PASS |
| Both bundles execute 32 calls and refuse from call 33 | PASS |
| `budget_warning` from call 22 in both | PASS |
| Harness task prompt states "Time allowance: 7 minutes" for the candidate, 8 for the control | PASS |

Both episodes end `FAIL` by design: the fake never edits source.

## The screen this week (not launched; needs a GPU go-ahead)

- **Question:** does the 7-minute cap keep c32's solves while bringing its time under v2's? Trace truncation can't tell (−1 to −4 vs v2 by this session's rules; ≈ preserved by Google's chronology).
- **Arms:** `ext-budgetaware-v2` (bench control bytes) vs `v2-c32-7m` (`12034feb…`).
  - OpenAI and Google prefer `v2-c32` as the comparator. Anthropic prefers v2, because time and solves vs v2 decide both the wall and the score.
  - Owner's call at launch. Don't switch after seeing results.
- **Panel, 20 tasks:**
  - swing15 (`eval/dev-loop/20261024-c32/swing16.json` minus exposure-flagged `marshmallow_1524`). It already contains c32's five late-edit tasks: marshmallow_1810, pvlib_1154, pvlib_1193, pydicom_965, sqlfluff_4834.
  - The five tasks v2 solved in all eight runs: pvlib_1224, pvlib_1589, sqlfluff_2419, sqlfluff_2573, sqlfluff_4753 (`eval/dev-loop/20261024-measurement/outcomes.json`).
  - Reconcile exclusions before freezing.
- **Runtime:** Kaggle 4×L4, the reviewed swing kernel, `time_scale` 0.75, as in c32 r4 and lean r1. Log the delivered scale. ≤ 4.5 quota-hours (10.89 left at 09:12 MDT; resets Fri 30 Oct 18:00 MDT).
- **Rule, fixed before any result** (complete, evaluable panel only; otherwise inconclusive):

  | Result | Reading |
  |---|---|
  | Net solves vs v2 ≥ 0 **and** no paired loss on the 5 v2-stable tasks **and** summed agent time ≤ v2 − 3% | **Advance:** upload `c32-7m` if the v2 anchor finished |
  | Net solves vs v2 < 0, **or** a loss on a v2-stable task, **or** summed agent time > v2 | **Park** the call lever; the thinking-light screen becomes the main line |
  | Anything else (e.g. time between −3% and 0) | **Inconclusive:** one repeat only after the quota reset |

- **Also report:** the late-edit tasks' outcomes, time-capped counts, post-budget calls, and the sensitivity view without flagged rows. One 20-task run cannot prove +2/54. It can catch a large loss or a failed time saving.

## Owner upload approval (2026-10-26, recorded before the screen result)

The owner approved uploading **`eval/packages/v2-c32-7m-20261026/submission.zip`** (SHA-256 `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d`) on **both** conditions:
1. this screen's pre-set rule gives **ADVANCE**;
2. the v2 anchor 57671612 **finishes** (scores without a runtime error).

The upload goes through `dev/exploratory_upload.py submit`: one attempt, no retry, and only when no submission is pending.

- **Missing gates, to be stated in the description:** B00 screen and repeat, disjoint validation, the promotion gate.
- **Learning question:** does c32-7m finish the 12 h wall, and what does it score hosted.
- **If either condition fails:** no upload. Fall back to the decision table in `research/strategy-reset-20261026/THREE_MODEL_SYNTHESIS_2026-10-26.md` §4 and §7.

## Result (2026-10-26, kernel finished 18:40 UTC): `kaggle-l4/out-v1/`, [`readout.json`](readout.json)

**Run.**
- 123-min session, 40/40 rows, 0 infrastructure rows, 0 flagged rows.
- Delivered time scale ≈ 0.596 (inter-token latency 31.7 ms, the same as c32 r4's calibrated 0.597).
- Cost **4.11 quota-hours** (estimate 4.2, cap 5.0). 6.78 quota-hours left before the Fri 30 Oct reset.

| | v2 | c32-7m |
|---|---|---|
| Solved (20 tasks) | 12 | 12 |
| Time-capped / reached call limit | 5 / 4 | 5 / 4 |
| Mean tool calls | 21.3 | 21.2 |
| Summed agent time | 5,550 s | 5,164 s (**−6.96%**) |
| Summed task duration | | **−8.54%** |

- **Net 0 (5 wins / 5 losses).**
  - Wins: pydicom_1000, pydicom_1050, sqlfluff_2998, pvlib_1606, sqlfluff_2573.
  - Losses: pvlib_1154, marshmallow_1810, pvlib_1193, sqlfluff_4151, pvlib_1707.
- **No loss on the 5 v2-stable tasks.** v2 itself missed sqlfluff_2573, which it had solved in all 8 earlier runs.
- **Late-edit tasks:** three were losses (pvlib_1154, marshmallow_1810, pvlib_1193); pydicom_965 was solved by both; sqlfluff_4834 by neither. That fits the concern that the 7-minute cut costs some of c32's late solves; the wins elsewhere offset them on this run.
- The sensitivity view without flagged rows is identical (no flags).

**Verdict under the pre-set rule: ADVANCE.** The panel is complete, net ≥ 0, there are no stable-task losses, and agent time is ≤ v2 − 3%.

**What it does and doesn't say:**
- On this panel, c32-7m **matched v2 on solves while using ~7% less agent time and ~8.5% less total time**.
- That makes it a wall fix. In total-duration units it sits at ≈ 0.915 of v2, below the reconciled cliff bracket (0.954, 0.996]. That bracket comes from one run, with a per-run time SD of ~5.6 pp.
- c32's earlier solve gain over v2 did **not** show here: one 20-task run, net 0, true effect plausibly −2 to +2.
- It doesn't establish a score improvement.

**Locked predictions vs result** (net / time / verdict):

| | Predicted | Result |
|---|---|---|
| Google | +1 / −4.0% / ADVANCE | |
| OpenAI | 0 / −5.0% / ADVANCE | |
| Anthropic | 0 / −3% / INCONCLUSIVE | |
| **Result** | | **0 / −6.96% / ADVANCE** |

OpenAI was closest. Anthropic had the net right and the verdict wrong.

**Next, per the owner's approvals:**
- **Upload:** condition 1 (ADVANCE) is met; condition 2 (anchor 57671612 finishes) is pending. If the anchor finishes, upload `12034feb…` once.
- **Friday:**
  - anchor finishes → option A + two full54 c32-7m vs v2 confirmation runs;
  - anchor times out → option A + option B.

## Hosted (2026-10-27, Claude)

- **v2 anchor 57671612** (byte-exact author zip `6ff73d10…`): COMPLETE, public **0.18**, no runtime error. Seen at 19:22 UTC, about 27 h after upload including queueing. So condition 2 is met.
- **Upload:** both conditions met, so `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d` was uploaded once via `dev/exploratory_upload.py submit` at 19:25 UTC as **57711443** (PENDING). Receipt: [`upload-receipt.json`](../../packages/v2-c32-7m-20261026/upload-receipt.json). The description names the missing gates (B00 screen/repeat, disjoint validation, promotion gate) and the learning question (does c32-7m finish the 12 h wall; hosted score vs v2's 0.18).
- **Reading, when it lands:** one hosted draw each. A gap of a few hundredths between 57711443 and 0.18 is within draw-to-draw noise (other teams' single draws of exact v2: 0.15, ≤0.13, ≤0.13). The finish/timeout bit is the informative part. The solve question stays with Friday's full54 confirmation ×2.
