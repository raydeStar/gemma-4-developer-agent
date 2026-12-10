# Weekend evidence audit — 26 October 2026

**Decision: c32 remains a promising development mechanism, but neither c32 nor c32-lean is a usable hosted result. Both timed out. Lean's single development screen does not establish a runtime offset or preservation of c32's gain.** The next research work should establish a trustworthy wall budget and same-account v2 anchor before spending the remaining quota on another incremental solve experiment.

This is a new, append-only research note. Historical acceptance decisions remain intact. No inference, new task execution, Docker job, candidate edit, upload, or external mutation was performed for this audit. B00 and promotion policy remain unchanged. Source projections use existing outcome/timing metadata; no reference patches, task corpus, or reserved task content was opened for the recomputation.

## Recomputed outcome accounting

The accompanying [script](audit_weekend_metadata.py) projects outcome, duration, call-count and evaluation-status fields from the named run summaries. Its [JSON result](weekend-metadata-audit.json) includes source-file SHA-256 hashes. All five panels have the expected returned row counts and no duplicated task/arm keys. A returned row does not mean its evaluation was valid.

| Panel | v2 solved/returned | Candidate solved/returned | W/L/T | Recorded task-time change | Flagged evaluation rows |
|---|---:|---:|---:|---:|---:|
| c32 r1, A100 full54, scale .61 | 13/54 | 10/54 | 0/3/51 | +3.05% | 4 rows, 3 tasks |
| c32 r2, A100 full54, scale .61 | 10/54 | 18/54 | 10/2/42 | -2.66% | 1 row, 1 task |
| c32 r3, L4 full54, scale .85 | 10/54 | 13/54 | 4/1/49 | +6.02% | 1 row, 1 task |
| c32 r4, L4 swing16, scale .75 | 5/16 | 8/16 | 6/3/7 | -6.36% | 0 |
| c32-lean r1, L4 swing15, scale .75 | 4/15 | 5/15 | 4/3/8 | -2.09% | 1 row, 1 task |

All panels cover the same four repository families: marshmallow, pvlib, pydicom and sqlfluff. Across c32's four runs there are **178 paired observations on 54 distinct tasks**, with **20 wins, 9 losses, 149 ties; v2 38 and c32 49 solves**. This corrects the later c32 readout's denominator of 23 wins. The 13 distinct tasks with any observed win are not 20 independent winning tasks. There is no task that wins in all four runs, because r1 has no wins; the exact A100 r1/r2 comparison has no repeated win.

For full54 alone the descriptive totals are **c32 41/162 versus v2 33/162**, 14W/6L/142T. These are three repeated panels, not 162 distinct tasks. The swing16 result must remain separately labeled; adding its net to the full54 nets does not turn `+11/4 = +2.75` into an estimate of full54 improvement.

The weighted recorded-duration change across all four c32 panels is **+1.45%**. These `duration_seconds` values include setup/verification overhead; they are not isolated model or agent time. This mixed-runtime descriptive quantity is not hosted-wall evidence, but it shows why an unweighted average described as “about zero” is insufficient for a bundle with very little margin. The actual hosted timeout is the decisive evidence.

## Sensitivity matters especially for lean

Excluding evaluation-flagged task-pairs and the existing exposure flag on `marshmallow_1524` gives:

| Panel | v2 | Candidate | W/L/T | Net |
|---|---:|---:|---:|---:|
| c32 r1 | 13/51 | 10/51 | 0/3/48 | -3 |
| c32 r2 | 10/52 | 17/52 | 9/2/41 | +7 |
| c32 r3 | 10/52 | 12/52 | 3/1/48 | +2 |
| c32 r4 | 5/15 | 8/15 | 6/3/6 | +3 |
| c32-lean r1 | 4/14 | 4/14 | 3/3/8 | 0 |

These sensitivity views supplement the original records; they do not delete errors or create complete qualification panels. c32 r3's stored `pydicom_901` flag is exit **2**, whereas its prose readout says exit 4. Both are flagged in the existing reporting convention; the numerical outcomes above are unchanged.

Lean's single extra solve is the pair whose **v2 evaluator exited 2** (`pydicom_1000`). On the other 14 pairs, lean ties v2 on solves and its recorded duration change reverses from **-2.09% to +0.97%**. There is only **one jointly solved task**, with essentially equal duration. Because that duration includes setup/verification, the reversal is not an isolated inference-speed finding. The result supports neither a demonstrated hosted offset nor a demonstrated slowdown: it is a small, noisy, partially flagged screen whose direction changes under its own sensitivity view.

The prior lean readout also records **six post-budget calls in each arm**. That observation does not show activation of the stop-after-budget instruction. The estimate that tidy would remove 90% of c32's waste did not become a measured effect in this screen.

## What the call-budget mechanism has actually earned

Metadata confirms that **8 of c32's 20 winning episodes** used more than 28 tool calls. Only **5 of the 20** additionally have a paired v2 run at its 28-call cap. Neither count proves those extra calls caused the win: they may include late checks after an already sufficient patch, and the comparison also shifts `budget_warning` from call 18 to 22. Identifying a necessary post-28 source edit requires permitted event evidence beyond this outcome-only audit.

The results are compatible with a useful call-budget effect. They are also highly variable: the first exact-runtime pair of nets is -3 and +8. Preserve c32's development acceptance without restating the `z=2.57` heuristic as calibrated statistical confidence. Its denominator uses a v2-derived noise estimate; the study mixes full54 and a selected swing panel, changes timing pressure, and examines a sequential stopping boundary. The rule was documented after the first two results, before subsequent runs, rather than preregistered before the entire study.

The swing panel is economical for the historical v2 swings. It excludes five tasks solved in all eight reference v2 runs, and cannot establish safety for those tasks or detect all newly unlocked tasks. “Same power at 37% of cost” is conditional on the measurement model, not a general property of all future candidates.

## Hosted evidence now closes the first question

The parent's read-only [hosted receipt at 2026-10-26 15:12:32 UTC](hosted-metadata-20261026T151233Z.json) confirms:

- **c32, submission 57605562:** notebook exceeded allowed runtime; blank public score.
- **c32-lean, submission 57639992:** notebook exceeded allowed runtime; blank public score.
- Available weekly Kaggle GPU quota in that receipt: approximately **10.89 hours**. This is a snapshot, not a reservation.

An API status of `COMPLETE` here means processing finished; the error text and blank score identify the timeout. It does not mean scored completion. These two outcomes reject the deployed wall-fit hypothesis for their respective runs. They do not adjudicate private-set solve quality or prove a runtime-saving mechanism absent.

## Missing comparisons and recommended next evidence

1. **Same-account, byte-exact v2 anchor.** The external .22 remains a development reference, not this account's newly verified score. Its own hosted finish/timeout and score are the missing calibration point. Preserve the existing authorization and quota checks; this research note launches nothing.
2. **A wall-budget audit on CPU before another candidate.** Read the pinned runner's timeout semantics and existing timing metadata to include setup, per-task execution, scoring/tests, in-flight model/tool overrun and teardown. The sum of nominal per-task caps is not the entire notebook runtime. Separate known measured costs from unavailable hosted quantities.
3. **Timing-only 7.0/7.5-minute counterfactuals, if supported by existing artifacts.** Count successful runs that finish by each cutoff; project timestamped tool names to identify source-mutating calls after it; keep call-capped and time-capped cases separate. Use only permitted existing traces, without displaying patches or test content. This estimates endangered successes and potential runtime savings; it is not a new scored result.
4. **Do not claim a pre-cutoff patch from its final diff alone.** Exact preservation requires a checkpoint or an event-complete mutation history proving the final patch already existed at that cutoff. A late edit might repair or harm the patch; a shell tool might mutate it. Timers must include an already-running call's overrun. If those facts are unavailable, report bounds and unknowns rather than asserting that a shorter cap would preserve the solve.
5. **Only then pick one deterministic budget comparison.** Prefer one cap-only treatment of a frozen baseline over adding further prompt rules. The lean screen cannot isolate the three prompt lines because its comparator was v2, not c32. The planned direct c32-versus-lean comparison with five stable-v2 safeguards was not what ran. With lean now timed out, repeating that comparison is lower priority than establishing a package that can finish.

The nine-minute extension is parked by the observed timeouts. Do not spend the last quota on multiple shallow screens or revive ParallelAgent, locator, verification, or training lanes without new discriminating evidence. Today's useful consensus is on the next falsifiable question: **can a frozen package preserve enough solves while demonstrably fitting the scorer's wall budget?** The clock has now vetoed two promising speeches.

## Timing-only c32 cap audit: useful risk counts, incomplete savings estimate

The L4 full54 run is the broadest existing same-hardware c32/v2 comparison. Its configured time scale is **0.85**; the readout reports delivered hosted-equivalent scale **0.687**. Those are different quantities. Relative 7.5/8 and 7/8 cutoffs of the configured eight-minute cap are **382.5 seconds** and **357 seconds**, respectively (current cap 408 seconds).

An initial internal calculation clipped `summary.duration_seconds`; it was rejected after cross-checking the runtime semantics because that field includes setup/verification. Do not use its apparent 4.30%/8.38% c32 reductions as agent savings. The saved script now instead projects **only trace `extra.event_type` and `extra.elapsed_s`**, from the task-prompt event to the last event. It does not inspect prompt, patch or test text.

| Arm | Original observed trace-span sum | Clipped span at 382.5s | Clipped span at 357s | Solved episodes with last event after 382.5s | Solved episodes with last event after 357s |
|---|---:|---:|---:|---:|---:|
| v2 | 16,247s | 16,133s | 15,795s | 1/10 | 1/10 |
| c32 | 17,402s | 17,204s | 16,619s | 4/13 | 6/13 |

After excluding the exposure-flagged task and the evaluation-flagged pair, c32's corresponding late-success counts are **3/12** and **5/12**. These are risk-exposure counts, not lost-solve predictions: the final valid patch could already have existed before the cutoff. Conversely, an earlier final event does not prove the same trajectory under a changed budget-warning schedule.

**Active-tail uncertainty prevents a precise savings claim.** Twenty-two of 54 c32 traces and 14 of 54 v2 traces end with a `thinking` event rather than a `final` event. The timestamp span can omit the remaining wait until a forced cancellation. No final event means neither zero remaining work nor an independently certified timeout. The model's in-flight request, budget polling, scoring, tests, setup and whole-notebook scheduling also remain outside naive clipping. The JSON reports the clipped spans for reproducibility, not a runtime forecast or wall guarantee.

This audit therefore does **not** select 7.5 versus 7 minutes. It supports choosing a cap-only comparison over automatically retaining lean's three unproven prompt changes, and requires the cap-cost/late-patch uncertainty to be resolved before choosing that comparison's cap. A separate runtime audit may provide stronger timeout metadata for the smaller lean panel; do not silently transfer those numbers to c32 full54.

## Sources

- `STATUS.md`, `AGENTS.md`, `DEV_LOOP.md`, `PROMOTION_POLICY.md`, policy/split metadata and the localization-audit exclusion manifest.
- `eval/dev-loop/20261024-c32/PROPOSAL.md`, `READOUT_2026-10-24.md`, `readout.py`, `readout.json` and the five explicitly named groups of summary artifacts hashed in this note's JSON.
- `eval/dev-loop/20261025-c32lean/README.md`.
- `eval/dev-loop/20261024-measurement/MEASUREMENT_PLAN_2026-10-24.md` and `NO_EDIT_SHAPE_2026-10-24.md`.
- `DAY_PLAN_2026-10-25.md` for the proposed direct comparison and accounting caveats, distinct from the subsequently executed screen.
- `research/strategy-reset-20261026/hosted-metadata-20261026T151233Z.json` for current hosted states and quota.
