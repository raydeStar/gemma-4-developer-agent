# Independent advisor brief — 26 October 2026

Prepared for the owner's parallel Google, OpenAI and Anthropic reviews. Read this factual packet before the recommendation. Record actual model/version if known; do not infer it from the product name. This session is research and planning only.

## Objective

Find one defensible next sprint toward matching 0.24 or exceeding the imported v2 reference by 0.03 (target 0.25). Distinguish a score on one public run from a repeatable expected gain. Recommend one mechanism, one affordable discriminating test, and a result that would make you abandon it.

## Fresh facts that supersede the weekend brief

Read-only Kaggle query at **09:12 MDT, 26 October**: [dated receipt](hosted-metadata-20261026T151233Z.json).

| Item | Verified state |
|---|---|
| Public leaderboard | Four teams at 0.24; subsequent displayed teams at 0.22 |
| c32, submission 57605562 | COMPLETE in API, **notebook runtime exceeded**, no score |
| c32-lean, submission 57639992 | COMPLETE in API, **notebook runtime exceeded**, no score |
| c32 SHA-256 | `306cbf423ea82a627edc642056d001b058bebe1ab270aaa7d35261a816ae15f9` |
| c32-lean SHA-256 | `750a08683062eb19dce5b9f6a12dd6aa0730a21f9f74eef948c6022c166b08f1` |
| Kaggle GPU quota | 19.11445 / 30 hours used; **10.88555 hours remaining** at observation |
| Quota refresh | API says 2026-10-31 00:00:00; Kaggle's UTC convention corresponds to Friday 30 October at 18:00 MDT |
| Own-account best shown | 0.15; byte-identical budget-fit repeat later scored 0.12 |
| v2 hosted anchor on this account | No `ext-budgetaware-v2` anchor appears in returned submission history |

The 0.22 is the external development reference, not a newly verified score for our exact local v2 archive. The external author's current leaderboard score does not bind that score to our imported bytes. Blank score with API COMPLETE must be read together with error_description.

## Weekend evidence, with denominators

The c32 change is v2's `max_tool_calls: 28 -> 32`; eight-minute cap and sampling unchanged. The warning threshold is hardcoded at ten remaining calls, so this also moves the first warning from call 18 to 22. Those two effects are not isolated.

| Paired panel | v2 | c32 | Wins / losses |
|---|---:|---:|---:|
| Full54, Vertex run 1 | 13/54 | 10/54 | 0 / 3 |
| Full54, Vertex run 2 | 10/54 | 18/54 | 10 / 2 |
| Full54, L4 run 3 | 10/54 | 13/54 | 4 / 1 |
| Swing16, L4 run 4 | 5/16 | 8/16 | 6 / 3 |

Descriptive total: 178 paired observations on 54 distinct exposed tasks, **20W / 9L / 149 ties**, 49 versus 38 recorded solves. Some rows are evaluator-flagged; see the audit's separate sensitivity view. The old '23 wins' numerator was incorrect. Mixed panels, runtime pressure, repeated tasks and sequential looks prevent interpreting +11/4 or z=2.57 as a confirmatory full54 effect estimate. The positive direction is a development lead.

c32-lean adds three prompt instructions concerning stopping after BudgetExceeded, edit argument formatting and recovery after missing old_string. It was tested **against v2, not c32**:

- 15 task pairs: lean 5/15 versus v2 4/15, 4W/3L; one v2 evaluator row flagged (pytest exit 2).
- Excluding that flagged pair as sensitivity only: **4/14 versus 4/14, 3W/3L**.
- Recorded task duration: raw **-2.09%**, sensitivity **+0.97%**. This field includes more than the agent loop, so it is not an inference-only saving. Only one jointly solved pair.
- Both arms made six post-budget calls across four tasks. The stop instruction's intended benefit was not visibly established.
- Both c32 and lean retain the prompt's historical '28 tool calls' text. Fixing it would create another candidate; it was not silently changed.

Detailed computation: [weekend evidence audit](WEEKEND_EVIDENCE_AUDIT.md).

## Relevant prior negative results

- ParallelAgent: measured batch-2 slowdown 1.15x exceeded its 1.10 limit; one of two real task runs crashed across interleaved compaction; secondary branches never edited. Parked.
- Forced early editing/read bans: lost 20 versus 25 across two full54 trials. Do not equate lack of an edit with proof that further reasoning is worthless.
- thinking_budget 2048: lost 7 versus 9 on a 20-task screen, about 4% faster. Six-minute cap plus smaller thinking/output caps lost 7 versus 12 on full54; that combined result does not isolate a 7.5-minute cap alone.
- Locator: lost 12 versus 14; on the examined solvable no-edit trajectories the eventual target file was already touched around call two.
- Source-refresh skill: did not activate in the bounded synthetic comparison. Host compaction callbacks are not available through the shipped declarative interface.
- R19b: both asserted and diagnostic feedback repaired both defective states and preserved both working states. No assertion-format lift.
- LoRA incurred a measured throughput penalty on the quantized model. No new training recommendation without a distinct latency case.

These are specific interventions and cohorts, not proofs that their entire research fields are exhausted.

## Constraints

- Frozen host: Gemma 4 31B CT quantization, official declarative swegemma/adk-submission stack, 4xL4, 12-hour overall limit. Model-side budget caps and declarative tools/skills are available; arbitrary host callbacks and server changes are not.
- Pinned local code and current evidence outrank old narrative summaries; old brief contained conflicting warning/compaction descriptions.
- B00, reserved splits, quarantines, reference/test patches and hidden answers remain untouched. Previously exposed development tasks are not fresh validation.
- DEV_LOOP.md controls published development testing; PROMOTION_POLICY.md controls uploads, reserved validation and promotion. Today's explicit research pause launches nothing.
- Vertex last ledger estimate: $163.21/$175 committed worst case; not live billing. No paid fallback assumed. Fresh local GPU availability is not assumed.
- SemaForge node was unreachable; workspace receipts are the available record.

## Questions to answer independently

1. Which is the first question to settle: our exact v2 hosted anchor, wall-budget feasibility, or another mechanism? Explain the opportunity cost of the slot/quota.
2. Does a **single change** from c32's eight-minute cap to 7.5 minutes offer enough potential saving to justify a paired development screen? Which archived timing evidence would refute it before inference? Compare c32-cap-only with lean-cap rather than quietly stacking changes.
3. What supported intervention could improve useful work per second despite prior negative thinking-cap, early-edit, locator and reviewer results? State how it differs from the failed intervention.
4. What experiment fits **10.89 remaining quota-hours**, including any earned repeat? Define comparator, full denominator, regression checks, timing pressure, error treatment and stop rule. Do not call a small swing panel statistically conclusive.
5. What evidence would change your mind? Separate direct evidence, literature transfer and speculation. Give one primary proposal and one fallback only.

Please preserve disagreements. Agreement on a prediction and a falsifying test is useful; three models choosing the same adjective is not.
