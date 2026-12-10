# Proposal: paired full54 ×2 screen, v2-c32 vs v2 (2026-10-24). NOT LAUNCHED.

## Candidate

`submissions/v2-c32` is v2 with `eval_config.yaml` `max_tool_calls: 28 → 32`. Nothing else changes.
- `agent.yaml`, `configs/sampling.yaml` and `prompts/system.md` are byte-identical to v2. The prompt still says 28.
- Provenance is in its `SOURCE.md`. The idea comes from Google's 10-24 review (lever #4 in the r20 doc).

## CPU check: PASS 5/5

The check (`cpu-check-*/cpu-check.json`) drove the real swegemma 0.2.11 harness with a scripted fake model making 34 calls.

| | v2 | v2-c32 |
|---|---|---|
| Calls executed | 28 | 32 |
| First refused call | 29 | 33 |
| First `budget_warning` | call 18 | call 22 |

- Only `eval_config.yaml` differs.
- The bundle is parser-safe.

## Why it might work, and what it costs

- In 30% of v2 runs the agent hits the 28-call cap with time left. 66 of those runs were solved anyway.
- Google traced pvlib_1160, pvlib_1165 and pydicom_965 emitting the winning edit at call 29, which v2 refuses.
- Cost: about **+3.0% mean task time** (v2 traces), on a hosted 12 h wall with ~1% margin. That cost doesn't show in a bench screen. It matters only at upload, where a wall offset is planned.

## Staged run (CPU only; nothing published or submitted)

- `full54-c32-vs-v2-r1/`: the dataset holds both launchers.
  - `launch.py`: r1, evidence to `raydestar/gemma-bench-7bb93f704c`.
  - `launch_r2.py`: r2, evidence to `raydestar/gemma-bench-9c36b7a642`.
  - `boot.py` and `boot_r2.py` are pinned to those launchers. `members.json` was re-hashed with `launch_r2.py` included.
- Identical engine to the 10-21 tidy and 10-20 v2 comparisons:
  - 54 tasks, both arms concurrent per task;
  - time_scale 0.61 on A100-40 (0.549 on 80 GB), the calibration that reproduces v2's hosted 0.22.
- Vertex specs: `eval/vertex/job-c32-r1.json` and `job-c32-r2.json`.

## Engine options and cost

| Option | Cost | Time to results | Notes |
|---|---|---|---|
| **A (recommended): Vertex, both runs concurrently** | **$24.52–27.32 expected, $36.44 worst** | ~5 h after capacity is found; no PC needed | Same engine as 4 of the 6 v2 baseline runs. Vertex ledger: committed worst $136.59 + $36.44 = **$173.03 of the $175 cap**, so this uses up the cap. |
| B: Vertex r1 now, r2 only if r1 is not clearly negative | $12.26–13.66 (worst $18.22), plus r2 later | ~5 h, then decide | Saves ~$13 if r1 is bad. |
| C: Kaggle 4×L4 offline bench, 2 runs | $0, about 24 of ~29 remaining weekly quota-hours | ~6 h per run | Scorer hardware, but two concurrent arms slow each other (M1: ≥1.15×), so not calibrated to the 0.22 baseline. Comparisons stay paired. |

Colab: ~187 CU until about 10 Nov, enough for 2 runs, but it needs the PC and browser on for about 5–6 h per run.

## Decision rules (fixed before launch)

Totals are summed over the 2 paired runs.

| Net (c32 − v2) | Decision |
|---|---|
| **≥ +3**, wins > losses, mean task time ≤ +5% | **Advance.** Build `v2-c32-lean` (c32 + v2-tidy's stop-after-budget and edit-argument lines as a wall offset) and run 2 more paired runs; then one hosted upload for the finish/timeout bit (owner OK). |
| +1 to +2 | **Inconclusive.** One more run when Colab units renew; no upload. |
| ≤ 0 | **Park** call-budget relief at 32 and record it in the ledger. Reopen only with a prompt-matched variant (prompt says 32), since the ledger records that bf-tools36 v1 was a weak delivery because its prompt still said 28. |

**Mechanism check.** These are reported whatever the result, so a pass has to come with the mechanism visible:
- count of c32 runs using calls 29–32;
- solves among them where the paired v2 run failed;
- v2 runs refused at call 29.

The v2 arms also add two more runs to the v2 baseline record (currently 6 runs, mean 12.83).

## Launch steps (after owner OK)

1. Publish: `kaggle datasets version -p eval/dev-loop/20261024-c32/full54-c32-vs-v2-r1/dataset -m "full54 c32 vs v2 r1+r2 20261024"`.
2. Submit r1 with `python eval/vertex/submit_job.py submit --spec-file eval/vertex/job-c32-r1.json --confirm`. This prints the $ estimate before it creates the job.
3. Submit r2 the same way with `--spec-file eval/vertex/job-c32-r2.json --allow-concurrent --confirm` (option A only).
4. Read the results with `python eval/dev-loop/screen_report.py --fetch <label>`.

Known stale test: `eval/vertex/test_vertex.py::test_submit_respects_ledger_and_concurrency` still assumes the old $100 cap. It is unrelated to this stage and was left unchanged.

## Launch record (owner chose option A, 2026-10-24)
- Dataset `raydestar/gemma-day-20261014` new version published; downloaded `launch.py` sha 299976ba… and `launch_r2.py` sha 3140a647… match the boot pins.
- Vertex r1 `5751515715391717376` (label full54-c32-vs-v2-r1-vertex-20261024, evidence raydestar/gemma-bench-7bb93f704c) and r2 `1529391064731877376` (label …-r2-…, evidence raydestar/gemma-bench-9c36b7a642) submitted, both SPOT A100-40, hard cap 6 h each. Ledger worst case after submit: $173.03 of $175.

## Upload plan (owner 2026-10-24: "If we have any gains at all we should submit too"; "we get one a day, so there's no reason not to")
Packages (`dev/exploratory_upload.py package`, parser-safe, agent.yaml at root): `eval/packages/v2-c32-20261024` sha256 306cbf423ea82a627edc642056d001b058bebe1ab270aaa7d35261a816ae15f9; `eval/packages/v2-c32-lean-20261024` sha256 750a08683062eb19dce5b9f6a12dd6aa0730a21f9f74eef948c6022c166b08f1.
Rule, fixed before the Vertex readout (today's slot resets 18:00 MDT):
- Vertex net >= +1 over the 2 runs: upload **v2-c32** today (the exact screened artifact). Missing gates: B00-paired screen/repeat, disjoint validation, offline promotion gate; hosted wall margin unmeasured (+3.0% task time on a ~1% margin). Learning question: does a 32-call v2 finish the 12 h wall, and what does it score hosted.
- Next day: **v2-c32-lean** (wall offset; its two prompt lines untested on the bench), then a byte-exact v2 anchor for our own hosted v2 finish/score.
- Vertex net <= 0: no c32 upload; today's slot goes to the v2 anchor instead (learning: our own hosted v2 finish and score).
