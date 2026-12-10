# Focused literature review: useful late work within the hosted clock

26 October 2026, America/Denver. Codex research subagent; this is part of the same OpenAI assessment, not an independent provider vote. Primary sources checked live today. Research and documentation only: no inference, GPU session, Docker task, task execution, candidate edit, upload, or final selection.

## Recommendation

The live 26 October receipt settles the immediate question: **both c32 and c32-lean exceeded the hosted runtime and produced no score**. The lean prompt offset did not establish a deployable candidate. The literature supports a narrower next direction: **establish the exact v2 hosted anchor, then assess one supported deterministic budget reduction that might preserve c32's useful late work**. It supplies no credible ready-made .25 recipe. [Read-only hosted receipt, 15:12:32 UTC](hosted-metadata-20261026T151233Z.json).

Treat c32-lean's stop and recovery instructions as unproven mechanisms. Its existing swing15 result reports six post-budget calls in each arm and a flagged-row sensitivity of zero net solves. The parent session's metadata audit reports that its nominal -2.1% mean-time result becomes +0.97% after excluding the flagged task. Faster aggregate time therefore does not establish the intended stop rule's effect. Equally, equal call counts do not establish equal tail duration; timestamps and generation time matter. [Local lean readout](../../eval/dev-loop/20261025-c32lean/README.md).

This review read the new hosted receipt but does not independently re-adjudicate the local verdicts or recompute their timing. The accompanying evidence audit controls those numbers. The parent's live quota check reports 10.89 Kaggle GPU-hours remaining; this is a ceiling to respect, not a reason to launch a campaign. All further execution remains outside this research turn.

## Five sources and their limits

### 1. Budget awareness: promising mechanism, already partly present here

[Budget-Aware Tool Use Enables Effective Agent Scaling, arXiv v2](https://arxiv.org/html/2511.17006v2), Liu et al.; first submitted 21 November 2025, revised 17 August 2026. Relevant sections: 3, appendix C.3/C.6 and G. The [Google Research page](https://research.google/pubs/cost-effective-agent-test-time-scaling/) still describes CATS; the current paper calls the method BATS. Use the versioned paper when discussing details.

**Finding:** Its coding appendix reports 500 SWE-bench Verified tasks with Gemini-3-Flash-Preview/mini-swe-agent: adding budget tracking at a 50-call limit raises resolve rate from 36.8% to 55.4%, with similar mean calls. Its early-stop evidence primarily concerns search agents.

**Implication:** The information agents receive about remaining work can matter independently of the maximum calls. That motivates separating c32's extra-call effect from its shifted warning.

**Counterevidence/limit:** Our v2 already supplies budget instructions and the harness supplies warnings. The paper does not establish a marginal benefit here. Its authors explicitly leave joint latency/token/call constraints and principled resource allocation unresolved. Copying BATS's verifier, retries, or host-side tracker is neither a supported submission recipe nor evidence it fits twelve hours.

### 2. Harness ablations: optional recall is not a solved source-loss problem

[An Empirical Study of Harness Design for Coding Agents, v1](https://arxiv.org/html/2609.20804v1), Fan et al.; 17 September 2026. Relevant sections: 2.3, 3.1–3.2, 4; appendix 9.6.

**Finding:** Across 176 settings, context management mainly prevents overflow. Optional retrieval of elided observations produces 15 gains, 14 losses and three ties over 32 matched settings, with a mean difference of -0.36 percentage points; usage is usually low. Bash-only interfaces can substantially hurt the smaller model. The study uses task-paired tests and multiple-comparison correction.

**Implication:** This is unusually close counterevidence to another passive source-refresh skill. A storage mechanism must prove activation and completed-task benefit. Tool removal is an experiment, not an automatic efficiency improvement.

**Counterevidence/limit:** The models are Nemotron-3 and Mistral, served in BF16 with SGLang, up to 300 steps, and a different harness. Its context policy cannot be transplanted into the frozen host. Results do not rule out a supported, reliably activated refresh action; they do rule out assuming that availability is enough. These are author results, not our replication.

### 3. Repeated-run variance: do not import another study's power number

[Identical Runs, Different Results: Benchmarking AI Coding Agents on Open-Weight Models, v1](https://arxiv.org/html/2609.33812v1), Ariño de la Rubia and Pafka; 27 September 2026. Relevant sections: 3.6 and 4.6–4.9.

**Finding:** The paper studies 584 runs, including six pairings repeated 52 times. Within-pairing variation exceeds several between-pairing differences; their small-run rankings are unreliable. The study carefully notes that shared baseline runs do not provide independent corroboration. It also distinguishes correlation between compute and score from a causal benefit of forcing more compute.

**Implication:** Report our fixed-panel paired outcomes, repeated tasks, runtime strata and missing rows separately. A c32 aggregate spanning different panels and timing pressure is development evidence, not one homogeneous effect estimate.

**Counterevidence/limit:** This is one machine-learning code-improvement task with a continuous score, not repository bug repair. Its tens-to-hundreds sample estimates must not become our required run count. Estimate uncertainty using our own frozen design and endpoint; do not spend quota copying its denominator.

### 4. Infrastructure: the clock belongs inside the experiment

[Quantifying infrastructure noise in agentic coding evals](https://www.anthropic.com/research/infrastructure-noise), Gian Segato / Anthropic; 5 February 2026.

**Finding:** Anthropic reports resource-configuration effects on coding evals, including a 1.54-percentage-point SWE-bench difference between 1x and 5x RAM over 227 problems with ten samples each. Time limits and serving conditions can also affect an end-to-end agent evaluation.

**Implication:** Calibrate and record the actual delivered runtime, container resources, inference stack and workload wall time. The local L4 label is insufficient evidence of scorer parity. An all-workload timeout is a separate operational failure even when the local solve comparison is positive.

**Counterevidence/limit:** The reported RAM experiment is not evidence that this competition's leaderboard is caused by hardware differences. It provides no valid conversion from our local mean task-time change to hosted completion probability. The host's fixed deployment constraints remain binding.

### 5. Compaction: preservation requires evidence, not a larger summary by default

[Effective context engineering for AI agents](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents), Anthropic; 29 September 2025. Relevant sections: context retrieval and compaction.

**Finding:** The engineering report discusses preserving critical implementation state during compaction and warns that aggressive compression can discard details whose importance emerges later. It describes Claude Code continuing with compressed context and recent files.

**Implication:** If a future recovery test is justified, measure the exact source facts available at the edit, whether the model rereads them, and whether the edit succeeds. Summary length or successful CPU storage alone is an insufficient outcome.

**Counterevidence/limit:** This is product engineering guidance, not a controlled Gemma experiment. We cannot configure the host's compaction policy. Our supported skill was unused in its live pair, and the 24 October local no-edit study reports the same median compaction count for solved and no-edit trajectories. Neither blanket source-retention changes nor an assertion that every no-edit failure is caused by compaction follows.

## The narrowed hypothesis and its falsifiers

**Primary hypothesis:** On eligible exposed development tasks under the pinned target-like runtime, a supported hard time-budget reduction can retain enough of c32's useful late-call work to improve completed solves while making the whole workload fit. This is a different candidate from c32-lean as uploaded. A 7.5-minute cap is a candidate diagnostic from the existing local plan, not a demonstrated safe cap or authorized upload.

This is a hypothesis about useful work per allotted wall time, not an instruction to force earlier edits. The [local no-edit study](../../eval/dev-loop/20261024-measurement/NO_EDIT_SHAPE_2026-10-24.md) reports that successful and no-edit episodes have similar exploration mixtures but different durations. It also separates call exhaustion from time exhaustion. These observations argue against calling all long exploration waste.

The cheapest next discriminating work is an archive-based, eligibility-filtered timing audit of existing c32 and c32-lean outputs, alongside planning the byte-exact hosted v2 anchor through the existing upload policy. Before additional model work, answer:

1. How much recorded wall time occurs after the first actual budget denial, separated into model generation and tool execution where available?
2. Does lean reduce that duration, or does the observed mean saving arise elsewhere? Preserve missing-timestamp rows.
3. On successful late-edit trajectories, what is the first successful source-edit call and elapsed time? A late emitted but denied edit is not a successful edit.
4. What differs between lean and c32 on the same tasks and runtime? If no contemporaneous direct comparison exists, state the gap rather than subtracting separately sampled arm means as causal evidence.
5. Which successful trajectories first produce the eventual source patch after each proposed tighter cap? Count these as successes at risk, without assuming earlier snapshots would pass. Calculate an optimistic wall-time-saving bound using recorded capped durations; include setup and generation/tool overshoot uncertainty. If even that optimistic bound is inadequate, park the cap without a model run.

The c32-lean upload has already **failed the deployment-feasibility question for that exact archive**. Abandon another prompt-offset attempt unless new activation evidence distinguishes it from this failure. **Falsify the proposed deterministic-cap route** if its optimistic saving is inadequate, or a frozen paired comparison loses the late successes that justified c32. **Do not infer efficacy** if a gain depends on flagged evaluation rows or the planned matched comparison is incomplete. If the byte-exact v2 anchor also times out, investigate the runtime/calibration gap before treating v2's external .22 as a reproducible hosted control here.

An archive audit can establish opportunity and disprove a claimed mechanism; it cannot predict counterfactual repaired outcomes or certify a hosted margin. If the mechanism is viable, the subsequent paired screen must keep one candidate, one comparator, one runtime and one frozen eligible panel, with stable solved-task controls, before any broader comparison. The final plan must state the panel and spending rule before results. No repeated peeking with an ordinary fixed-sample z threshold should be relabeled confirmatory inference.

## Choices this review would not fund next

- Another passive source-memory tool, unless activation is solved through the supported surface and measured first.
- A heavy budget planner/verifier copied from BATS: our local checklist/reviewer evidence and host restrictions remain stronger transfer evidence than the paper's headline score.
- A bash-only rewrite or removal of working editing tools on efficiency intuition alone. Removing three unused graph schemas is narrower, but still changes prompts and needs its own measured rationale.
- A nine-minute cap after two eight-minute c32 variants have timed out. More time per task and a full-workload time limit are competing constraints.
- More repeated swing runs merely to make a small net positive cross a convenient significance threshold. A screening panel can reject an obvious loss; it cannot estimate broad .03 lift without the appropriate breadth and design.

## Facts to put to the three independent advisers

Ask each adviser to make one quantitative prediction about the same next comparison: retained solves, whole-workload time direction, intended behavior activation, and the cheapest result that would make them abandon it. Supply the negative evidence alongside the successes. Distinguish agreement about the target population from agreement about a deployable treatment. Agreement between providers is useful for choosing a test; it adds no observations to the experiment.

The principal uncertainty is now narrower than on 24 October: there is development evidence for additional call budget, but two hosted packages have failed the clock. The research supports establishing the exact comparator and measuring a deterministic time tradeoff before purchasing another architecture. The laboratory does not award points for keeping its lights on.
