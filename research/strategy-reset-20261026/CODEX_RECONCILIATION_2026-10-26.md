| Decision / question | Reconciled answer |
|---|---|
| Cap savings reaching total task duration | About **92–96% of the percentage saving**, conditional on unchanged overhead. In seconds, fixed-overhead accounting transfers **100%**; actual changed-cap transfer is unmeasured. |
| Anthropic cliff bracket | **Weakens**, rather than validates, a hosted cliff at 0.925–0.96. Agent-only arithmetic reproduces **0.9251–0.9579**; corresponding total-duration scenario is **(0.9540, 0.9959]**, sensitivity **(0.9613, 1.0040]**. Neither is a measured hosted threshold. |
| Cancellation / non-agent gate | Silent time before the deadline is reconciled below. Actual cancellation latency cannot be separated from setup, validation and cleanup with the available timestamps. |
| Late-success tree comparison | **Unknown for all nine late successful observations (seven distinct tasks)**. No cutoff/final fingerprint pair is available in inspected metadata. |
| Frozen screen prediction | **Net 0 solves; summed agent time −5%; zero stable-task losses → ADVANCE**, conditional on a complete evaluable panel. Low confidence. Frozen at **2026-10-26 16:40:25 UTC / 10:40:25 MDT**. |

| Historical run / arm | N | Summary duration D (s) | Observed agent span L (s) | Silent pre-deadline tail G (s) | Setup/validation/cleanup residual O (s) | Post-deadline cancellation C (s), accounting bound |
|---|---:|---:|---:|---:|---:|---:|
| c32_r3 / ext-budgetaware-v2 | 54 | 17615.71 | 16250.59 | 723.67 | 641.45 | 0–94.80; included in O |
| c32_r3 / v2-c32 | 54 | 18677.05 | 17407.38 | 589.94 | 679.73 | 0–116.57; included in O |
| c32_r4 / ext-budgetaware-v2 | 16 | 5575.15 | 5043.02 | 158.07 | 374.06 | 0–111.45; included in O |
| c32_r4 / v2-c32 | 16 | 5220.48 | 4437.21 | 462.91 | 320.35 | 0–78.90; included in O |
| lean_r1 / ext-budgetaware-v2 | 15 | 5312.34 | 4603.58 | 282.10 | 426.67 | 0–95.96; included in O |
| lean_r1 / v2-c32-lean | 15 | 5201.38 | 4530.39 | 253.69 | 417.31 | 0–170.73; included in O |
| bf_l4 / ext-budgetfit-v5 | 54 | 17490.23 | 16073.67 | 313.54 | 1103.02 | 0–105.51; included in O |
| bf_l4 / v5l-bflimits | 54 | 18367.99 | 16982.30 | 102.18 | 1283.51 | 0–129.79; included in O |

| 8 → 7 minute cap scenario / arm | N | Saved agent seconds | Agent saving | Total-duration saving | Percentage transmission | Projected total vs paired v2 |
|---|---:|---:|---:|---:|---:|---:|
| c32_r3 / v2-c32 / all_metadata | 54 | 1214.79 | 6.75% | 6.50% | 96.36% | -0.87% |
| c32_r3 / v2-c32 / sensitivity | 52 | 1180.89 | 6.78% | 6.54% | 96.41% | -0.67% |
| c32_r4 / v2-c32 / all_metadata | 16 | 347.43 | 7.09% | 6.66% | 93.86% | -12.59% |
| c32_r4 / v2-c32 / sensitivity | 15 | 302.43 | 6.66% | 6.23% | 93.56% | -12.62% |
| lean_r1 / v2-c32-lean / all_metadata | 15 | 387.44 | 8.10% | 7.45% | 91.98% | -9.38% |
| lean_r1 / v2-c32-lean / sensitivity | 14 | 387.44 | 8.45% | 7.77% | 91.91% | -6.87% |
| bf_l4 / ext-budgetfit-v5 / all_metadata | 54 | 564.85 | 3.45% | 3.23% | 93.69% | not paired with v2 |
| bf_l4 / ext-budgetfit-v5 / sensitivity | 52 | 564.85 | 3.55% | 3.32% | 93.62% | not paired with v2 |

| Cliff calculation, units of r3 v2 | Budget-fit, finished twice | v5l, timed out | Conditional finish/timeout bracket |
|---|---:|---:|---|
| 54 task metadata: agent-only, clipped to 408 s | 0.9251 | 0.9579 | (0.9251, 0.9579] |
| 54 task metadata: total duration, clipped agent + retained residual | 0.9540 | 0.9959 | (0.9540, 0.9959] |
| 52 task sensitivity: agent-only, clipped to 408 s | 0.9318 | 0.9651 | (0.9318, 0.9651] |
| 52 task sensitivity: total duration, clipped agent + retained residual | 0.9613 | 1.0040 | (0.9613, 1.0040] |
| Observed total durations, original unequal caps 480 vs 408 s | 0.9929 | 1.0427 | Not comparable as a cap-normalized bracket |

| Late c32 success | Run | Scaled 7-minute cutoff (s) | Last observed span (s) | Final patch characters | Cutoff tree / patch fingerprint |
|---|---|---:|---:|---:|---|
| marshmallow_1810 | c32_r3 | 357 | 381.55 | 871 | unavailable; difference unknown |
| pvlib_1193 | c32_r3 | 357 | 390.71 | 1015 | unavailable; difference unknown |
| pvlib_1589 | c32_r3 | 357 | 382.88 | 1316 | unavailable; difference unknown |
| pydicom_965 | c32_r3 | 357 | 383.61 | 1914 | unavailable; difference unknown |
| sqlfluff_4834 | c32_r3 | 357 | 376.64 | 1201 | unavailable; difference unknown |
| marshmallow_1810 | c32_r4 | 315 | 329.97 | 1141 | unavailable; difference unknown |
| pvlib_1154 | c32_r4 | 315 | 359.64 | 734 | unavailable; difference unknown |
| pvlib_1193 | c32_r4 | 315 | 345.20 | 853 | unavailable; difference unknown |
| sqlfluff_2998 | c32_r4 | 315 | 346.69 | 1488 | unavailable; difference unknown |

# Codex reconciliation — 26 October 2026

## Accounting and what remains identifiable

This is a CPU-only reconciliation of the four requested historical runs, using Anthropic's existing structural metadata extract. It is an independent recomputation of the arithmetic, **not an independent extraction of raw traces**. No current kernel, screen outputs, hosted status, model, bundle, patch text, thoughts, test output or task corpus was opened or changed. The filename inventories are confined to the four historical roots. Earlier reviews are preserved.

For each episode, let `D` be summary duration, `L = max(step elapsed, observation elapsed) − task_prompt elapsed`, `G = max(cap − L, 0)` for an explicitly time-capped episode and zero otherwise, `A = L + G`, and `O = D − A`. Thus **D = L + G + O**. Original scaled caps are 408 s for r3, 360 s for r4 and lean, and 480 s for budget-fit/v5l. This reproduces Anthropic's agent timing to rounding.

**G is the unobserved interval leading up to cancellation, not evidence that cancellation itself took that long.** Across all arms it totals 2,886.10 seconds. Calling those seconds setup or post-timeout cleanup would undercount active budget consumption. Conversely, the post-deadline cancellation duration is not logged independently in this extract. The `C` column gives zero to the whole residual on explicitly timed-out episodes; it is an accounting ceiling under the stated timing approximation, not an estimate. Setup/validation/cleanup excluding that cancellation is `O − C`. Non-timeout unlogged finalization also remains in O.

Trace pre-prompt setup supplies a directly observed *part* of O: v2/c32 r3 75.92/76.10 s; r4 102.61/102.72 s; v2/lean 230.52/230.57 s; budget-fit/v5l 504.63/505.73 s. These are totals, not per-task averages. They cannot separate all environment setup from final verification. The 278 records include 20 non-timeout episodes without a final-event endpoint, another reason not to claim exact agent-end measurements. Outer `wall_seconds` adds only 0.56–3.41 s per complete arm beyond summed summary durations.

The pinned `swegemma-0.2.11` wheel explains the missing boundary: `harness/agent_runner.py` starts the trace after sandbox creation (493–500), records the task prompt (748–752), uses an async timeout (718–727), catches timeout (1026–1031), then calls `stop_agent_session` (1045–1046). `context.py` holds actual start/end monotonic times (183–193), but they are absent from the sanitized extract. `evaluate.py` starts task timing at 233 and passes that original timer into Phase 2 verification at 353–377. Consequently neither last-event time nor summary duration alone identifies cancellation acknowledgment. **The retrospective gate is closed as far as these artifacts permit: the silent tail is accounted for; the exact three-way split is explicitly not identifiable.**

## How much cap saving survives overhead

For identical trajectories and fixed overhead, `S = Σmax(A − new_cap, 0)` and `D_new = D − S`. Every second saved in A then saves one second in D. The ratio of *percentage* reductions is `(S/D)/(S/A) = A/D`, about 92–96% here. This distinction prevents treating overhead as if it consumes 4–8% of saved seconds. If cancellation, validation, setup or trajectory changes, actual transfer is `S − ΔO`; these archives do not measure ΔO for a newly cut cap.

The 7-minute cap removes a plausible 6.50% and 6.66% of c32 total duration in r3 and r4 respectively (6.54% and 6.23% in sensitivity views). **Against v2, however, the projected full54 advantage is only 0.87% raw / 0.67% sensitivity**, whereas r4 is about 12.6% faster. The swing panel and full54 are different task mixtures, so this is not a stable hosted saving. Seven-and-a-half-minute projections are retained in the JSON; their raw c32 total savings are only 2.64% r3 and 2.90% r4. The current 7-minute screen therefore has a plausible time-saving mechanism, but neither score preservation nor hosted sufficiency follows.

All negative agent outcomes remain in the raw metadata accounting, including `exit=-1` no-patch/time-cap failures. Sensitivity removes paired evaluator flags (`exit=2/4`) and the previously exposure-flagged task: r3 54→52, r4 16→15, lean 15→14, budget-fit/v5l 54→52. This is a sensitivity analysis, not a new validation cohort or deletion of failures.

## Does this validate Anthropic's cliff?

**It weakens the claimed narrow hosted bracket.** I reproduce 0.9251 for budget-fit and 0.9579 for v5l using agent-only timing capped counterfactually at 408 seconds. Carrying each run's own non-agent residual through the same calculation gives **(0.9540, 0.9959]** in total-duration units. Removing the two flagged/exposed pairs gives **(0.9613, 1.0040]**. Budget-fit's original residual is 1,103.02 seconds against v2's 641.45; v5l's is 1,283.51. Omitting that difference moves the apparent edge downward.

The raw 54-task total-duration endpoint bootstrap intervals are budget-fit **[0.8944, 1.0201]** and v5l **[0.9236, 1.0760]**, from 5,000 paired task resamples with seed 20261026. These are uncertainty intervals for cross-run bench ratios; **they are not a confidence interval for a hosted cliff**. They exclude scorer drift and changes in trajectory caused by the counterfactual cap. Two hosted completions share one bench estimate here, rather than providing two independent time calibrations. Skill/runtime differences in v5l further weaken its use as an upper boundary.

There is also a clock distinction: local summary duration includes Phase 2 verification. The existing [official-source timing review](../r7-hosted-timing-model-20261017.md), section 1, records that hosted sandbox setup counts toward the 12-hour patch-generation budget while patch validation does not. I did not refresh those online rules during this restricted audit. Thus total bench duration is the requested accounting proxy, **not a directly measured 12-hour hosted charge**. The actual generation-only bracket is not identifiable from these aggregates. These data neither establish that v2 must time out nor calibrate a 15–35% completion probability.

## Late source state

The nine observations above are the late successes after the scaled 7-minute cutoff in the sensitivity cohorts. The available metadata gives final patch sizes but no size/hash/tree snapshot at the cutoff. The four root inventories contain no checkpoint/tree-hash/patch-hash named files; the structural extract supplies no time-indexed tree fingerprints. This is a statement about inspected metadata, not proof that every possible file elsewhere was searched.

**I cannot establish that any final tree differs from, or equals, its cutoff tree.** A late editing-tool event or a command category can identify possible mutation, but cannot prove a net tree difference or that the change was necessary. Equal patch sizes alone would not prove equality either. I have not converted either provider's command classification into state proof, and have not reopened command arguments or patch content to try to reconstruct it.

## Prediction locked before this reconciliation was completed

The separate [prediction receipt](CODEX_RECONCILIATION_PREDICTION_2026-10-26.json) was written at 16:40:25 UTC before reading any screen results and was preserved unchanged:

- Candidate `v2-c32-7m`, SHA-256 `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d`, against `ext-budgetaware-v2` on the frozen 20 tasks.
- **Net solves: 0. Summed agent-time change: −5%**, i.e. `ΔΣA = −0.05 × ΣA_v2`; **zero stable-task paired losses**.
- **Rule prediction: ADVANCE**, conditional on all 20 pairs being evaluable. An incomplete panel is INCONCLUSIVE under the frozen rule.
- Low confidence: judgmental plausible net range −3 to +3 and time change −12% to +3%; these are not fitted statistical intervals. Existing c32 gains can offset cap losses, but one stable-task loss reverses the verdict.

ADVANCE here is a prediction of the screen rule, not promotion, final selection or upload authorization. The running kernel was neither touched nor awaited. No anchor result was inspected.

## Receipt and verification

Reproduce with [reconcile_accounting.py](reconcile_accounting.py), using only the existing sanitized [runs_extract.json](../r21-reset-20261026/runs_extract.json). The [JSON receipt](CODEX_RECONCILIATION_2026-10-26.json) records input/script/prediction hashes, full per-episode numeric accounting, both cohorts, 7.0/7.5 projections, bootstrap settings and filename inventories. CPU arithmetic checks verify the duration identity and nonnegative residual for all 278 records, 54/52 matched cliff cohorts and nine late observations. No harness was run. No amount of decimals can replace a missing stopwatch.
