# Does the research support this direction? — 26 October 2026

**Verdict: yes to researching budget efficiency and establishing the v2 anchor; not yet to selecting 7.5 minutes or forecasting a 0.25 score.** The new archive audit makes cap preservation more plausible for c32, but also shows that its estimated saving may be insufficient. Research must be allowed to reject the proposed cap.

This is an addendum to the morning assessment, written after the owner asked whether research could support and validate the direction. No inference, task replay, GPU allocation, Docker work, candidate edit, training, upload or promotion was performed. No additional agents were delegated in this turn. Existing trace metadata and primary research sources were read; no protected task content was used.

## 1. What published research supports, and what it does not

### Early termination can preserve quality, but a clock cutoff is not the same intervention

[EET: Experience-Driven Early Termination for Cost-Efficient Software Engineering Agents, v2](https://arxiv.org/html/2601.05777v2), revised 20 April 2026, accepted to ACL 2026 Findings. The authors report 19–55% lower cost across three SWE-bench Verified agents with at most 0.2 percentage points of resolution loss. Their method retrieves structured experience from earlier successful executions and uses confidence thresholds during patch generation and selection. Threshold tuning shows substantial quality losses at more aggressive settings.

**Use here:** investigate repeated or unnecessary work after an adequate patch, and quantify the false-stop cost. **Do not infer:** that a universal 7.5-minute cap gives the same benefit, that API-dollar savings equal L4 wall savings, or that their experience mechanism can be shipped through our fixed runtime. This is positive evidence for the research class, not a transferable effect size. No published experience dataset or benchmark solution is imported into this workspace.

### Time adherence and productive allocation are different goals

[On the Clock: Towards Punctual and Productive Time-Budgeted AI Agents, v1](https://arxiv.org/html/2610.10833v1), 7 October 2026. On Qwen3.6-27B/MLE-Bench Lite and Qwen3-4B/Zork, timing feedback and enforcement improve adherence. The study also finds that extra available time need not improve task quality; learned policies can fill it with repeated actions. Prompt-only budget instructions are unreliable.

**Use here:** measure finished-task quality and elapsed time separately, and prefer an enforceable supported control over assuming the model obeys a stop sentence. **Limit:** different tasks/models; its custom timing hooks are not available merely because our YAML exposes callbacks. It does not tell us which of Gemma's late reasoning is expendable.

### Resource preference is not evidence of resource value

[Where Should a Stuck Agent Spend Its Next Tokens?, v1](https://arxiv.org/html/2610.28834v1), 20 October 2026. The paper holds failed checkpoints fixed while varying computation, information and feedback. It finds important differences between resource types and warns that an agent's preference for feedback need not match measured repair value.

**Use here:** ask what intervention changes the result, using a common state and budget when an affordable diagnostic is justified. **Critical transfer limit:** the paper's stronger repository information packets use reference-fix-derived location/behavior; its feedback includes designated benchmark target tests. Those are experimental instruments, not a permitted source for our candidates. The paper explicitly distinguishes information's potential value from a system's ability to obtain it. We use its experimental-design lesson, not its answer-bearing inputs.

### Recognizing blocked work is another distinct mechanism

[Knowing When to Stop: The Evidence-Action Gap in Coding Agents, v1](https://arxiv.org/abs/2610.31895), 22 October 2026. The authors inject environment blockers and study how agents respond after enough evidence of an impasse exists. Escalation tools/monitoring reduce continued unproductive activity.

**Use here:** separate a deterministically refused edit from uncertain but potentially productive reasoning. **Limit:** injected external blockers and later environment restoration differ from this autonomous competition; no human-handoff route is available mid-submission. This study does not validate stopping all long tasks or imply we can add its external monitor.

The earlier [budget-aware tool-use paper](https://arxiv.org/html/2511.17006v2) and [infrastructure-noise study](https://www.anthropic.com/research/infrastructure-noise) remain relevant for budget signals and runtime matching. None of these sources independently validates a 7.5-minute Gemma setting or a +0.03 gain. Agreement among advisors would help choose the test, not add experimental observations.

## 2. New CPU-only research on our actual traces

Reproducible projection: [audit_cap_support.py](audit_cap_support.py). Dated output, including source hashes and per-episode records: [cap-support-20261026T152626Z.json](cap-support-20261026T152626Z.json).

Inputs: c32's L4 full54 run and lean's L4 swing15 run, with the existing exposure-flagged task and evaluator-flagged pairs excluded from behavioral inspection. This leaves **52 c32/v2 pairs and 14 lean/v2 pairs**, or 132 existing episode records. Earlier raw outcomes and flags remain in the morning audit. These are not fresh validation cohorts.

The first audit lacked some cancellation time. Here the `error_message` metadata supplies explicit session timeouts: 18 of 52 c32 and 13 of 52 v2 episodes in the full panel. For those, the configured timeout is included in estimated active duration. Tool-response timestamps are also included. Three c32 and one v2 endpoint remain uncertain. This improves the estimate without claiming exact hosted wall time.

| Projection from fixed observed trajectories | c32, eligible full-panel subset | Lean, eligible swing subset |
|---|---:|---:|
| Existing candidate solves | 12/52 | 4/14 |
| Agent-time clipping at 7.5-minute equivalent | **2.78%** | **3.91%** |
| Candidate's clipped time versus its same-study unchanged v2 | **3.44% slower** | **2.69% faster** |
| Successful episodes ending after 7.5 cutoff | 3 | 2 |
| Those with a recorded successful source-like editing-tool response after cutoff | **0** | **1** |
| Agent-time clipping at seven-minute equivalent | 6.78% | 8.45% |

These columns are different cohorts and pressure settings. They are not a direct c32-versus-lean experiment. All percentages describe estimated active time on already observed trajectories, not total notebook savings or a counterfactual solve rate. The smaller panel's estimates differ from the earlier 3.7% figure because this view excludes the flagged pair and includes response timestamps.

**The supportive finding:** c32's three late successful episodes (`pvlib_1193`, `pvlib_1589`, `pydicom_965`) had their last recorded successful source-like editing-tool responses at about 315.2, 73.5 and 333.5 seconds, respectively—before the 382.5-second test cutoff. Late completion alone overstated their known edit risk.

**The counterexample:** lean's successful `pvlib_1707` run had an editing-tool response at about **344.9 seconds**, beyond its **337.5-second** cutoff. A fixed-trajectory truncation removes that edit. We have not determined whether it was necessary for the final success; the earlier patch is ungraded. This is a concrete reason not to call the lean cap reduction free.

**The unfavorable finding for the proposed exact cap:** c32's estimated 2.78% saving is below the morning plan's provisional 3% engineering bar and leaves its clipped active time above unchanged v2 in this comparison. Do not relax that bar because the estimate is close. The cap could still be useful, but this evidence does not establish that it is enough to finish hosted evaluation.

## 3. What remains unknown after this audit

- `edit_file`/`write_file` success metadata does not prove the entire final patch already existed. Shell commands can mutate files. One of the three late c32 successes has a command response beyond the 7.5-minute cutoff; cancellation can also interrupt an in-flight action.
- 'Source-like' is a path-based filter excluding obvious scratch/test locations, not semantic proof of production code. No patch-state snapshots were graded or reconstructed here.
- A changed time budget changes initial budget information and can change the trajectory from the beginning. Identical-trajectory clipping is useful for screening a hypothesis, not causal validation.
- Setup, model startup, hidden workload composition and termination overhead remain outside this estimate. Binary hosted timeouts do not reveal how much runtime must be saved.
- Missing endpoints remain missing. The script does not relabel them as safe early completion.
- This is one full-panel L4 repeat and one selected swing run; no confidence interval or population effect is claimed from the clipped percentages.

The same permitted metadata also weakens an arbitrary 40-model-call cap: only four of the 52 c32 episodes exceed 40 model calls, and three of those were solved. That is a narrow opportunity with concentrated success exposure, not demonstrated useless work. Per-step `llm_call_count` is not a cumulative call index; use actual event order and the runner's counting semantics in any follow-up. No turn-cap candidate was built.

## 4. Research gates that can validate or reject the direction

| Research question | Cheapest useful evidence | Supports proceeding | Rejects or redirects |
|---|---|---|---|
| Is our exact comparator operationally viable? | Verify imported v2 package identity now; its own hosted anchor after execution resumes | Scored completion supplies a current same-account control | Timeout or package mismatch requires revisiting runtime/calibration assumptions |
| Are late successes already represented by the earlier patch? | Existing checkpoints, or complete mutation histories including shell actions, for the late successful episodes across existing repeats | Final source state demonstrably precedes the cutoff | Necessary successful changes occur after it; absent state proof stays unknown |
| Is the saving large enough to justify a new screen? | Reconcile cancellation time and non-agent overhead; extend the same metadata projection to existing repeats with each runtime reported separately | Saving is robust and not dependent on evaluator flags or a few outliers | Even favorable clipping is inadequate, or estimated saving is unstable |
| Does the model preserve quality under the actual changed cap? | One fixed, paired development screen with stable solved-task checks, only after the earlier research gates | Real time reduction and complete quality/regression gate pass, then earned exact repeat | Quality loss, no runtime saving, or incomplete panel; record and park |

An offline archive audit can reject an implausible hypothesis and raise confidence in a mechanism. It cannot fully validate the changed agent's behavior. A paired execution and then hosted completion remain necessary for those claims; neither was performed here.

## Decision update

**Continue the budget-efficiency research. Keep the v2 anchor as the next proposed hosted information-gathering step. Keep 7.5 minutes provisional, and do not launch a GPU screen merely because the literature discusses early stopping.** The c32 edit chronology is encouraging; the time-saving magnitude and hosted sufficiency are unresolved. A smaller cap is one way to test that tradeoff, not yet the established best treatment.

Before committing the remaining quota, finish cancellation/non-agent accounting and compare final patch state at the proposed cutoff where existing artifacts permit it. If that work cannot show a plausible saving with acceptable source-state risk, the next decision should change—not the definition of success. A research proposal deserves a cross-examination, not a character reference.
