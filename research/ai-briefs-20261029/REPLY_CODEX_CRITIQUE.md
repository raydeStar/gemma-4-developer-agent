# CODEX — strategy critique, 29 October 2026

**Use the remaining weeks to acquire two strong, completed final options, rather than treating thirty uploads as thirty private lottery tickets.** Keep Friday's staged confirmation; spend subsequent compute on one credible solve candidate per week. Consider a bounded, separately authorized c32 experiment, not an unconditional switch of the repeat queue. Confidence: moderate about allocation, low about any numerical probability of first place.

**Independence disclosure:** mandatory `STATUS.md` reading exposed Claude's headline recommendation and odds before I read this brief. I never opened `research/second-pick-20261029/`. This is an independent assessment, not a blinded one. This task writes this reply only; the companion brief has its own reply. No operational changes or remote mutations occurred.

**1. Allocation and decision points**

The strongest positive evidence remains c32: 20 wins/9 losses over **178 paired observations on 54 distinct tasks**, not four independent full54 replications. The three full54 runs total +8/162; the selected swing16 contributes +3. The +8 full54 run drives much of the result. Its hosted timeout is equally real. The 7-minute variant has a completed hosted result but no demonstrated solve gain.

Plan approximately **28 usable starts**, with two additional slots as upside, not a commitment. A pending run, UTC-day limit and 26–27-hour turnaround prevent literal daily starts. Slot counts below are planning allocations, not booked capacity.

| Window | Hosted allocation | Kaggle compute and change trigger |
|---|---|---|
| Oct 29–Nov 5: ~7 slots | Approved c32-7m repeats; optional c32 experiment described below | Friday: c32-7m/v2 full54 ×2, 22.8 h expected, 26.5 h cap. v24 timing screen only if its entire 5.05 h cap fits afterward. |
| Nov 6–12: ~6 slots | Current approved leader; any c32 experiment still within its fixed allowance | One frozen solve candidate ×2 full54, at most 26.5 h. First choice only if the companion reply's structural hypothesis earns admission; otherwise reserve compute for the incumbent. Finish paper before Nov 12. |
| Nov 13–19: ~6 slots | Approved survivor repeats | Repeat the same promising candidate or test the next evidence-backed candidate, not both. Require complete paired evidence and a plausible measured wall margin. |
| Nov 20–26: ~6 slots | Last already-authorized candidates, then repeats | Prioritize disjoint qualification/confirmation over another speculative variant. Check eligible cohort availability using metadata before spending compute. |
| Nov 27–29: ~3 slots | Frozen, completed, approved contenders only | Resolve uncertainty and check artifacts; no new mechanism. Nov 29 is a conservative last-start target, not the official deadline. |

Off Kaggle: default **$0 committed**, reserve up to two approximately $30 two-pair blocks, within the owner's actual remaining budget. Use them to repeat the week's same candidate when the answer changes selection, or finish qualification after obtaining a concrete cost estimate. They do not authorize a second solve candidate that week. No attractive candidate means no spending; unused quota is cheaper than a polished null result.

**Optional c32 allocation:** at most six of those hosted slots, stopping after two scored completions. Exact archive: `eval/packages/v2-c32-20261024/submission.zip`, SHA-256 `306cbf423ea82a627edc642056d001b058bebe1ab270aaa7d35261a816ae15f9` (rehashed). This needs a new explicit exploratory exception: c32 exceeds the queue's 0.95 duration requirement and lacks B00 screen/repeat, disjoint qualification and a passing promotion gate. Cost: at most six submission opportunities, approximately a week of serial turnaround; no new paid inference proposed. Question: can frozen c32 produce completed runs, and does its completed-score distribution justify retaining it as an option? A public score cannot establish private lift.

At an **assumed**, unmeasured 30% independent completion probability, six attempts have an 88% chance of at least one finish and 58% of two. That illustrates option value; it does not estimate the actual probability. Zero finishes exhausts the allowance; one finish triggers a new decision, not automatic retries. Without that exception, all slots remain with the existing authorized queue. I would not allocate all thirty to c32 on today's evidence.

**2. The next seven days**

Use UTC dates for upload accounting. The following is a preference whenever a slot is actually free; pending submissions always take precedence. Submission 57749966 is pending in the supplied record, not freshly polled here.

| UTC date | Preferred action |
|---|---|
| Oct 29 | Wait for 57749966; if it finishes and the slot is free, approved leader repeat. |
| Oct 30 | Approved leader repeat; Friday compute begins 18:00 MDT, independently of hosted availability. |
| Oct 31 | Approved leader repeat. |
| Nov 1 | Approved leader repeat; finish both confirmation runs before interpreting them. |
| Nov 2 | First c32 exploratory slot only if separately authorized; otherwise leader repeat. |
| Nov 3 | Next eligible slot under the same rule. |
| Nov 4 | Next eligible slot under the same rule. |

This preserves the staged Friday comparison. It estimates the quality cost of the wall-safe fallback; it cannot prove a +2/54 improvement. A PARK or duration above 0.95 calls for owner review of the queue, not an automatic replacement. The v24 timing screen's +5% allowance is **research eligibility**, not compliance with the upload queue's −5% requirement. Reset becomes Friday 17:00 MST from Nov 6.

**3. Model audit and cheapest checks**

**C2 has an actionable selection-model omission.** `c2_maxofn.py` describes a run-level shift shared by public/private halves, but computes private performance from two unconditional draws. It never conditions on selecting the public winners. That is correct for its independence case, not its shared-shift sensitivities.

I checked this in memory with the existing fitted shifts/task probabilities, the script's 25 quadrature nodes, 15,000 synthetic campaigns of 30 runs, seed 20261029, and earliest-entry tie-breaking. Each run draws public/private counts independently conditional on the **same** shift. Selecting the top two public runs gives:

| Shared-shift SD | Original private max-of-two | Private max-of-two after public selection |
|---|---:|---:|
| 0 | 0.165 | 0.1650 |
| 0.25 | 0.165 | 0.1774 |
| 0.50 | 0.166 | 0.2055 |

Monte Carlo standard errors are 0.00024–0.00032; model uncertainty is vastly larger. This excludes timeouts and assumes preserved run outcomes. It is a sensitivity demonstration, not a forecast. Neither shared correlation nor independence is established.

| Assumption | Cheapest useful check |
|---|---|
| Exactly 58 public/62 private, truncation, preserved rather than rerun private outcomes, best of two | Read official evaluation/selection documentation or obtain organizer clarification. Public rules alone do not settle every implementation detail. |
| Four reported draws identify v2's mean | Audit archive identity, censored `<=8` observations, reporting selection, dates and scorer changes; sensitivity-fit with each observation omitted. |
| Finishing is independent of score | Jointly model completion and score using all receipts. Fast successful trajectories and slow hard trajectories can couple them. |
| Dev-task heterogeneity transfers to private repositories | Sensitivity over task mixtures and repository clusters; do not inspect hidden material. |
| All entry counts are repeated identical bundles; rivals are exchangeable | Count known artifact-specific submissions only; unknown entries remain unknown. No defensible calibrated first-place probability follows from C2. |
| A fixed bench-time cliff exists | Update with v2 and c32-7m completions. One cross-bundle timing chain cannot establish a universal cutoff. |
| c32 p=0.03 proves improvement | Account for fifteen explored variants, repeated tasks and the selected swing panel; report run-level sensitivity. |

**4. Final selection**

Recommend two completed submission IDs to the owner using artifact-specific paired evidence, completion history, and sensitivity to public/private correlation. Under independence, more identical uploads do not improve the private distribution once two eligible draws exist. Under shared run quality, public score is informative; shrink that signal instead of either trusting it completely or discarding it.

Choose two c32 entries only if its estimated advantage survives reasonable uncertainty; otherwise diversify across the strongest credible bundles. Different task wins are a correlation clue, not an ensemble: final scoring does not combine their patches. For otherwise equivalent entries, favor earlier timestamps; the [competition rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules) specify earlier-entry tie-breaking and private ranking. Owner makes the actual selections.

**5. Blind spots**

The [official prize page](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/prizes), retrieved through indexed page text, lists a **$10,000 E2B/E4B bonus** requiring one final selection. Assess it separately; it may improve prize prospects while reducing main-track first-place probability. The companion candidate brief remains 31B-only.

Teaming can contribute a genuinely different strong bundle; check combined submission-count eligibility before Nov 25. Do not privately exchange competition code before a permitted merger. The [paper track](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper) requires a submitted writeup by Nov 12, not merely a draft; attached private resources can become public after the deadline. Schedule writing and inspect disclosure deliberately. Neither papers nor teaming discussions were initiated here.

Local evidence: `CANDIDATE_GRADES_2026-10-27.md`, `PLAN_TO_FINAL_2026-10-27.md`, Friday runbook, `FRONTIER_2026-10-26.md`, paper measurements/C2 source, and `eval/packages/upload-queue.json`. These recommendations change no existing approval.
