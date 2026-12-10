# Tier 1 — Batch 2 runner

All local model results are TIER1-PROXY. This runner has no Kaggle upload path.

```powershell
.\.venv-kaggle\Scripts\python.exe -B -m unittest discover -s tools\fast_tier_v4 -p test_fast_tier.py
.\.venv-kaggle\Scripts\python.exe -B tools\fast_tier_v4\runner.py batch --hours 12 --budget-origin 2026-10-07T00:09:53.198873+00:00
```

The example uses a finite 12-hour window including setup. Leaving the origin unset preserves the first historical window. The prepared copy has passed CPU checks but has not run inference. It waits for the upload target because the instruction orders Kaggle submission before Batch 2.

Tier 0 uses real dispatch, recovery, extraction and submission with mock I/O, replays 143 C01/C02 responses and rejects all 31 missing-old-string edits. No inference or Docker tasks run in Tier 0.

Every throughput, baseline and variant episode uses 40 turns. B00's archived six tools, .2 temperature, .95 top-p, top-k 64, thinking 4096, output cap 16384, context 32768 and prefix caching are retained. The existing one-minute session, 10 counted tools and 60-second command bounds remain explicit. These time/tool bounds come from the retained local evaluation contract; 40 turns is the user's correction to the sample's 50-turn default. No reduced episode budget is used here.

The first batch's five graded 50-turn episodes are PROBE under the append-only eval/fast-tier/batch2-preparation-20261007/batch1-budget-adjudication.json. They are excluded from baseline, calibration and runtime selection. Originals and the sixth ungraded episode remain unchanged.

Qualification reuses 14 classified tasks with source-bound receipts and continues the remaining 211 without retrying prior errors. All 225 remain in the manifest; four burned tasks remain excluded from solver validation. Revision, dataset SHA, IDs, repositories and base commits are checked. Source-only archives go to solvers; reference/test patches remain confined to authorized grader workers.

Four arms use the same three qualified eligible tasks and seeds 17/29 at 40 turns: 1 slot MTP on, then MTP off at 2, 3 and 4 slots. Solver+grader episodes/hour excludes server startup and includes concurrent qualification contention. Arm outcomes stay separate from baselines. The fastest complete measured arm is selected. Differences cannot be attributed solely to MTP because slot count also varies. Probe/load failures are FALLBACK events; the prior multi-slot MTP invalid-vector-subscript remains a known limitation. No runtime upgrade occurs.

Two B00 seeds run on qualified eligible tasks as they become available. ALWAYS/NEVER/SOMETIMES requires both seeds; incomplete tasks stay UNKNOWN. SOMETIMES is an exploratory dev panel, not untouched validation. Optional variant queue entries have name and absolute submission directory fields. Exact task+seed comparisons report resolved counts, discordants, McNemar p, task-cluster bootstrap delta/CI and plumbing/resource guardrails. The 10-point halfway deficit is recorded, not a batch stop.

Errors are grouped by repo and root evidence/cause. Each failed gold/empty control and preparation failure is one error event, with distinct error tasks counted separately. Unknown underlying causes remain unknown. Causes at >=50% of events receive a proposed next-batch fix in the final report; none is applied mid-batch.

Normal tool/time/turn exhaustion retains gradeable patches. The independent classification guard catches misclassified budget exhaustion and unexpected errors marked successful. Stops: Tier 0 failure, in-episode plumbing, runner classification error, frozen-file change or budget cap.

Freeze occurs once after all edits and CPU checks. Prior records remain unchanged. The WSL/Windows relay binds only to loopback and preserves request bytes. Physical GPU baseline/peak and exact owned process/container receipts are retained. Cleanup stops owned work while preserving reusable isolated files. There are no automatic retries, unrelated process kills, global Docker cleanup, promotions or submissions in this runner.

The single calibration.csv accepts separately authorized hosted submission receipts; calibration-append cannot upload. No fabricated historical proxy or hosted values are added.
