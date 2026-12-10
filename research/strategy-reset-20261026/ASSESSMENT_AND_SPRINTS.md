# Assessment and recommended sprints — Monday, 26 October 2026

**Recommendation: keep the 32-call mechanism as a development lead, but make wall-time feasibility the next gate. Establish the exact v2 hosted anchor, use existing traces to assess one cap-only challenger, and spend the remaining GPU quota only after that tradeoff survives review.** Neither c32 nor c32-lean has produced a hosted score. There is no demonstrated route to 0.25 yet.

This is the OpenAI assessment for the owner's parallel advisor review. Research and planning were requested; no inference, benchmark execution, GPU session, Docker task, training, candidate change, submission, final selection or promotion was launched. Documentation and CPU-only metadata analysis were performed. Historical records, B00 and reserved cohorts remain unchanged.

## What changed this morning

The [09:12 MDT Kaggle receipt](hosted-metadata-20261026T151233Z.json) confirms four public leaders at **0.24**, **both c32 submissions timed out**, and **10.88555 / 30 weekly GPU quota-hours remain**. The earlier pending status of c32-lean is obsolete. API `COMPLETE` plus an empty score is not success; its error description explicitly says the notebook exceeded runtime.

The external v2 bundle remains the 0.22 development reference. Our account has no v2 anchor in the returned submission history; its best shown score is 0.15 on budget-fit, whose identical repeat scored 0.12. This does not invalidate the v2 research, but it means the baseline's exact hosted behavior on our account remains a material missing observation. The imported Version 10 bundle has provenance in `submissions/ext-budgetaware-v2/SOURCE.md`; an anchor must reverify those bytes rather than fetch the author's latest version.

The [weekend metadata audit](WEEKEND_EVIDENCE_AUDIT.md) corrected and narrowed the evidence:

| Evidence | Defensible interpretation |
|---|---|
| c32: 20W / 9L / 149 ties on 178 paired observations, 54 distinct exposed tasks | Positive development direction across repeated tasks; not 23 wins, not 178 independent tasks, not a calibrated +2.75/54 effect |
| Full54 c32 alone: 41/162 versus v2 33/162, across three repeats | A useful lead with substantial sampling and runtime uncertainty; the first two run nets were -3 and +8 |
| Lean: 5/15 versus v2 4/15; excluding the flagged pair, 4/14 versus 4/14 | No established preservation of c32's gain; c32 itself was not the comparator |
| Lean duration -2.09% raw, +0.97% after flagged-pair sensitivity | The reported saving is not robust, and recorded duration includes non-agent work |
| Six post-budget calls per arm | No visible improvement in that count; equal counts alone do not establish equal time spent |
| Both exact uploaded archives timed out | Their deployment-feasibility hypotheses failed on those runs, regardless of positive development solves |

The c32 stopping statistic z=2.57 is a historical development rule, not confirmatory confidence. The study mixed panel sizes, selected swing tasks, runtime pressure and sequential looks using a control-derived variance estimate. Preserve its acceptance decision as development history; do not turn it into a promise of leaderboard lift.

## The research has narrowed, but not to a guaranteed knob

The strongest target remains **useful source work that is cut off by call or time budgets**. Existing traces show some solvable failures already touched the right file near call two. That weakens another locator investment. Similar exploration patterns in solved and no-edit runs also argue against treating every long trajectory as useless dithering.

The 32-call treatment changes both available actions and budget-warning timing. Pinned code does not expose an independent warning threshold. Eight of twenty winning episodes used more than 28 calls; only five also had their control at its call cap. Neither count proves all of those late calls caused the solve. This is enough to investigate, not enough to assume that cutting later time is free.

Five primary sources are reviewed with dates and transfer limits in [FOCUSED_RESEARCH.md](FOCUSED_RESEARCH.md). The most relevant findings are:

- [Budget-aware tool use, v2](https://arxiv.org/html/2511.17006v2) supports measuring budget signals and resource allocation. Our baseline already has budget text and warnings; its results do not establish an additional benefit here or solve our joint wall/token/call constraint.
- [Harness-design ablations](https://arxiv.org/html/2609.20804v1) found that optional recall was rarely used and did not improve mean accuracy. This agrees with the activation problem in our source-refresh experiment, while using different models and runtime.
- [Infrastructure-noise research](https://www.anthropic.com/research/infrastructure-noise) reinforces treating execution conditions as part of the experiment. It does not certify local/hosted equivalence or explain this competition's scores.

These findings support a narrow measurement-and-budget route. They do not justify reopening every parked architecture. The earlier verification-format hypothesis did not win R19b; I am not carrying it forward as today's primary recommendation.

## Candidate question and unresolved choice

**Primary mechanism to assess:** retain 32 available calls, reduce only the per-task time cap enough to fit the workload, and determine whether the quality gain survives. Treat 7.5 minutes as the first modest diagnostic, not as a safe setting. A seven-minute version is a different candidate and requires a separate decision; do not automatically walk down a cap ladder after each timeout.

My preference is to assess a **cap-only change on frozen c32**, whose solve evidence is stronger. The runtime subreview prefers a **cap-only change on frozen lean**, the last submitted wall-offset base. Both are legitimate designs; current comparisons do not settle which base is better. Keep this disagreement visible in the provider discussion. Do not combine a new cap, prompt-number correction, thinking limit and stopping text into one challenger.

The [runtime audit](RUNTIME_OPTIONS.md) illustrates the risk: in the existing selected lean panel, clipping estimated active time from eight to 7.5 nominal minutes removes about **3.7%** of agent time, but **two of five successful episodes end beyond the new cutoff**. Their successful patches may have existed earlier. This is a trajectory-clipping estimate, not predicted lost solves, not a hosted margin, and not evidence that 3.7% is enough.

Summary task duration cannot be used directly for this clipping because it includes setup/verification. Missing final events and in-flight cancellation must remain explicit. The full54 cap audit therefore needs agent-loop timing and, where available, patch-state chronology before choosing the treatment. No hidden scorer content is needed or permitted.

The broader c32 L4 audit flags **4/13** successful episodes ending beyond the 7.5-minute-equivalent cutoff and **6/13** beyond seven minutes (sensitivity: 3/12 and 5/12). It cannot give a precise saving because 22/54 traces end in a thinking event with an undocumented active tail. This makes cap selection a research decision, not an automatic fallback after lean's timeout.

## Proposed sprint sequence

These are proposed work packages, not running jobs or automations. Today's research pause remains in effect. Do not interpret old 'any gain -> submit' language as authorization to launch a new package during this pause.

| Sprint | Work and output | Decision gate |
|---|---|---|
| **0 — completed this morning** | Live submission/leaderboard/quota receipt; archive hashes; corrected paired accounting; pinned runtime review; focused primary-source research; neutral advisor packet | Both timeouts and lack of a robust lean offset are shared facts |
| **1 — next research block, 60–90 minutes** | Compare independent advisor replies against the same packet. Finish the existing-trace cost frontier: actual agent seconds, setup, denied-call tail, late successful source mutations, available patch checkpoints, missing timing. Separate call-capped from time-capped episodes | Choose one supported treatment only if plausible time saving and endangered solves are acceptable. If patch preservation is unknown, label it unknown. No fresh tasks or inference to fill the gap |
| **2 — next eligible hosted slot, after research is resumed** | Review one byte-exact v2 anchor using its existing provenance, current policy/authorization and slot checks | A score supplies a same-account calibration point, not runtime headroom unless actual generation duration is available. A timeout means reassess the execution/calibration assumptions before making the 32-call challenger more expensive |
| **3 — one bounded development screen** | If earned and resumed, one cap-only challenger versus its frozen eight-minute parent, same runtime and fixed eligible panel; include target late trajectories and stable-v2 regression checks | Complete evidence, realized timing reduction, and no observed solved-task loss on the regression subset. A neutral small sample is screening evidence, not proven noninferiority or +0.03 lift |
| **4 — earned exact repeat, then separate efficacy comparison** | Repeat the whole unchanged screen only if its gate passes. Next compare the surviving exact archive with v2 on a broader development cohort after resources permit | Preserve denominators, all errors and losses. Only repeated survival supports spending on the broader v2 question; normal qualification/upload requirements remain separate |

The uploaded v2 anchor is the recommended use of the next slot, not something performed today. A timeout only says runtime exceeded the limit; submission-to-result elapsed time includes queueing and cannot estimate the overrun. Do not infer private workload size or a required saving from two binary timeout outcomes.

## Spending and measurement rules for the proposed next protocol

- Live remaining notebook quota is **10.89 hours**, not yesterday's estimated 14.5. Reserve at most **four quota-hours for one complete screen and four for an earned repeat**, leaving about 2.89 hours uncommitted. These are planning ceilings, not permission or a claim that a particular panel fits. Confirm charging rate, setup/teardown allowance and active jobs immediately before use.
- This is a prospective revision to Sunday's unexecuted six-hour screen / eight-hour reserve plan. The prior plan cannot fit the current balance. If a complete panel with regression checks cannot fit four hours, leave it unrun and wait or make a new explicit resource plan; do not shrink its denominator mid-run or silently move to Vertex.
- No paid Vertex/API fallback is assumed. The last ledger's $163.21/$175 commitment is historical, not fresh billing. Local GPU availability and Colab balances were not refreshed, because this turn launches no compute.
- Before execution freeze exact hashes, eligible task list, source exclusions, runtime, arm order, timing pressure, quality/timing endpoints and full schedule. The selected swing panel alone cannot establish whole-workload timing or broad improvement. Do not spend the quota on multiple candidates with one weak sample each.
- Proposed development screening rule: all scheduled pairs evaluable; no prompt/protocol errors; aggregate challenger net >=0; no stable-regression losses; positive realized agent-time savings on raw and predeclared sensitivity views, with at least 3% as a provisional engineering bar for a 7.5-minute test. **Three percent is a proposed filtering threshold, not a proven hosted safety margin or statistical confidence level.** Agree on the final threshold before any result and reject the time-saving claim if it depends on removing a flagged pair.
- Incomplete/error panels are inconclusive. Keep them recorded. No automatic retries, fresh validation consumption, same-day prompt chasing or repeated peeking until an ordinary z statistic passes. Exact repeats are separate decisions after the first complete screen clears its stated gate.
- Estimate efficacy against v2 separately. Passing a cap-preservation screen does not show superiority to v2; a hosted public gain permits review, not causal attribution, private-set assurance or automatic promotion.

## What would make us pivot

1. **v2 anchor times out:** the imported .22 does not supply a usable same-account reference. Revisit package identity, pinned runtime and available finish evidence; do not treat more call capacity as the immediate route.
2. **Tighter caps threaten the useful late work that makes c32 interesting:** abandon the 'free offset' story. A runtime/quality compromise can still be considered, but it must be named and compared explicitly.
3. **No supported cap has plausible saving:** the fallback is a CPU-only census of physical model turns and pure refused-call tails. Current lean data already weakens this route: solved runs reach 35 model calls while the observed maximum is 36; a cap of 40 saves nothing there and a cap below 35 risks solves.
4. **No affordable hypothesis survives:** stop at the documented unknowns. Another prompt, reviewer, adapter or nine-minute cap is not earned merely because the clock has moved forward.

The target is still 0.24 to match and 0.25 to exceed the 0.22 reference by 0.03. Today's success is a sharper, testable choice with a working runtime case, not a more confident forecast. The stopwatch has acquired veto power; we should let it speak before the next upload.

## Artifacts for the other advisers

- [Neutral factual brief](ADVISOR_BRIEF.md): send this first to reduce recommendation anchoring.
- [Provider comparison and decision record](CONSENSUS.md): Google and Anthropic responses remain pending here.
- [Recomputed weekend evidence](WEEKEND_EVIDENCE_AUDIT.md) and [machine-readable audit](weekend-metadata-audit.json).
- [Supported runtime options](RUNTIME_OPTIONS.md), including the minority preference for lean as the cap baseline.
- [Primary-source research](FOCUSED_RESEARCH.md), including negative evidence and transfer limits.

SemaForge was queried and unreachable. No service was started; all research records remain in this workspace. No existing job was stopped.

## 09:30 MDT research addendum

The owner requested research to support or reject the proposed direction. [New validation research](PROPOSAL_VALIDATION_RESEARCH.md) adds four primary sources and a CPU-only trace projection. On the eligible c32 L4 subset, all three late successful episodes had their recorded editing-tool changes before the 7.5-minute cutoff, but projected active-time savings are only 2.78% and leave c32 3.44% slower than same-study v2. Lean has a concrete successful edit beyond its corresponding cutoff. This supports continued budget-efficiency research, not selection of 7.5 minutes or relaxing the provisional 3% bar. Candidate bytes and execution remain unchanged.
