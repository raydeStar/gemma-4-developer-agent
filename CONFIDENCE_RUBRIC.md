# Confidence rubric for subsequent Gemma 4 experiment passes

Frozen 2026-09-26 before the next candidate is selected. Scores are evidence
grades, not probabilities of success.

## Five dimensions

Each dimension is scored 0–5.

1. **Direct evidence** — How directly do preserved failures/controls support the
   proposed mechanism?
   - 0: unrelated intuition
   - 3: repeated correlation or one controlled result
   - 5: replicated causal isolation on the target failure class
2. **Independent corroboration** — Is the mechanism supported by a separate
   source, repeat, official design, negative control, or disjoint artifact?
   - 0: one anecdote
   - 3: one independent supporting source/control
   - 5: multiple independent repeats or disjoint validation
3. **Shippability and parity** — Can the exact mechanism be represented in the
   declarative competition contract and exercised locally without a private
   runtime-only patch?
   - 0: illegal/unavailable
   - 3: legal but locally unqualified
   - 5: legal, compiles, and uses qualified local/hosted-parity paths
4. **Risk-adjusted value** — Expected task benefit after accounting for call,
   latency, context, tool-format and regression risk.
   - 0: known net loss
   - 3: bounded upside with material guardrails
   - 5: large likely upside with small, measured downside
5. **Generalization** — Likelihood the finding applies beyond one memorized
   trajectory or task wording.
   - 0: task-specific patch knowledge
   - 3: mechanism spans a recognizable failure class
   - 5: repeated benefit across disjoint repositories/tasks

## Decision bands

- **High confidence / hot-run eligible:** at least 18/25, no dimension below 3,
  one mechanism, frozen unchanged control, and no hard disqualifier.
- **Medium confidence / research only:** 14–17/25, or one dimension below 3.
  Static checks may continue; do not spend a candidate task run yet.
- **Low confidence / stop:** 0–13/25. Preserve the finding but do not iterate.

Hard disqualifiers override the total: hidden-answer dependence, evaluator
weakening, non-shippable runtime patches, more than one changed mechanism,
unbounded cost, unavailable control, or risk to unrelated work.

## Pass record format

Every pass records:

- candidate and one falsifiable mechanism;
- pre-pass dimension scores, total and decision band;
- exact evidence for each score;
- permitted next action (static audit, one hot trial, exact repeat, or stop);
- post-pass observed result and updated scores;
- explicit confidence statement and non-claims.

No exact repeat is admitted unless the first hot trial passes all frozen quality
and infrastructure gates. No disjoint validation is admitted unless the repeat
passes. A clean output without a strict task gain is not a win.

## Stop rule

Stop autonomous experimentation when no untested candidate scores at least
18/25 with every dimension at least 3. At that point, state the unresolved
problem, the missing evidence needed to raise confidence, and the best research
questions for the user's next-step job. Do not manufacture another prompt or
spend a task run to avoid stopping.

