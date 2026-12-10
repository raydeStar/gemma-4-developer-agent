# Candidate qualification and promotion policy v1

Effective 2026-09-28. B00 stays the retained baseline. Grounded-repro-v1 is
rejected for promotion after hosted 0.05 versus B00 0.12. Neither fact rewrites
the original receipts. See `experiments/process-v1/candidate-status.json`.

This policy operationalizes the experiment-loop skill's paired controls, exact
repeats, disjoint validation, and resource safeguards. The existing confidence
rubric remains byte-for-byte unchanged. The policy is necessary process, not a
guarantee that a local win transfers to Kaggle.

## Stages and authority

1. **Research / static admission.** State one falsifiable mechanism, alternatives,
   intended failure stage, observable target-model behavior, and what would
   refute it. Apply the unchanged rubric: 18/25, every dimension >=3, no hard
   disqualifier. This only permits proposing a separately authorized hot screen.
2. **Cheap paired screen, then exact repeat.** Freeze both complete agent bundles,
   evaluator, runtime, sampling, limits, task metadata and order before execution.
   Minimum two tasks across two repositories, each with contemporaneous B00 and
   candidate. Repeat the entire panel unchanged only after the first pass clears
   its predeclared gates. At least one task must win on both passes, with no losses.
3. **Disjoint validation, then confirmation.** Only a repeated-screen survivor
   earns this cost. Predeclare a metadata-only cohort of at least six eligible
   tasks across two repositories. It must be disjoint from the screen and all
   tasks used to design/select this candidate. Confirm the whole panel once
   unchanged; never selectively repeat winners. For normal upload eligibility:
   at least two distinct repeated-win tasks across two repositories, zero paired
   losses, and at least two baseline-solved tasks preserved as regression checks.
4. **Hosted experiment.** Pass the offline gate, compile the exact package without
   inference, and bind compilation/evidence to archive and member hashes. Obtain
   explicit user upload authorization; check live quota/status; upload once.
   Accepted/PENDING is not a score. Leave final selection and B00 alone.
5. **Promotion review.** Require the local gates plus an error-free scored hosted
   result tied to the exact uploaded archive that improves on the retained hosted
   baseline. A public improvement permits review, NOT automatic promotion, a
   causal claim, or a private-set guarantee. Explicit user promotion approval is
   still required. Ties do not establish lift; regressions block promotion.

These panel sizes and zero-loss/25%-cost guardrails are conservative operational
defaults, not statistical significance thresholds. Declare scope and resource
budget before any runs. If an eligible cohort or affordable budget is unavailable,
stop at research; do not silently shrink the denominator. No fresh tasks have
been selected or opened to establish this policy.

## Evidence that must travel with the candidate

- Exact SHA-256 member map, including included prompts/subagents/configs, plus
  baseline identity. An edited prompt is a new candidate, not an exact repeat.
- One pinned runtime receipt (model/checkpoint/quant, server, sampling/context,
  compaction/cache, runner and tool schema) and evaluator receipt. Pair both arms
  on the same runtime. A changed runtime starts a separately identified study.
- Frozen stage plans and explicit schedules. Preserve every scheduled attempt,
  including failed/incomplete/error results. Chronology must show the screen
  repeat completed before validation and plans existed before their runs.
- Metadata-only eligibility review with all applicable split/consumption/
  quarantine sources hashed, the candidate's design-task set, and an opaque
  holdout-exclusion attestation. Do not open holdout content to check this.
  The known exclusions are a floor, never a complete substitute for current
  ledgers. A reviewer must reconcile additional ledgers before admitting tasks.
- Per-run source verdict and trace references, hashes, measured wall time,
  physical model calls and completion tokens. No source snippets, issue text,
  reference patches, test patches or hidden assertions belong in gate evidence.
- A mechanism review tying BEFORE/AFTER behavior to actual target-model event
  references, including counterexamples. An aggregate PASS or a CPU retriever
  success does not establish why the agent improved. Review successful patches
  with zero successful diagnostics, budget saturation and termination anomalies.
- A fidelity review explicitly describing the local/hosted gap; never certify
  equivalence merely because model aliases or architectures match.

## Outcomes, denominators and resource guardrails

Keep PASS, valid FAIL, ERROR, INCOMPLETE and UNVERIFIED separate. A clean solver
timeout/turn-budget failure is a FAIL, not removable infrastructure noise.
Infrastructure failures do not enter solve rates, but leave the scheduled cohort
incomplete and block qualification. Do not relabel or silently replace them.
Use append-only adjudications and a separately approved full replacement plan.

Report distinct tasks/repositories and repeated runs separately; paired wins,
losses and ties per task/trial; stable wins across repeats; and all missing/error
counts. Never call four runs on two tasks four independent wins. Report task
types, including unknown, separately. Broad claims across creation and repair
require appropriate coverage; do not manufacture gold labels to fill a gap.

On jointly solved pairs, candidate measured wall seconds, physical calls and
completion tokens must each stay within 1.25x baseline. Report all runs as well;
failures are not fast wins. No candidate protocol/context/output-limit errors.
Budget exhaustion must be accounted for, with anomalies reviewed rather than
hidden behind a final PASS. Threshold exceptions require a new pre-outcome plan,
not post-result rationalization.

## Frozen history and contamination

`BENCHMARK_TIERS.md`, old `bench_*` schedules and old status recommendations are
historical; their instructions do not authorize current execution. Their old
quick panel includes quarantined `fastapi_14482` and must not be rerun. Preserve
the files as evidence. Never reopen its quarantine. The audit's 13 excluded task
IDs and all later exclusions remain excluded from behavioral qualification.
Previously exposed tasks may support declared development screens where permitted,
but cannot be called fresh validation or an untouched holdout.

Keep historical E10 score mistakes/corrections, receipts, ledgers and the rubric.
New negative results go into new dated records, not overwrites. Do not select or
inspect task content just to fill in a plan template.

## Executable gate and safe upload path

`official/probes/promotion_gate.py` is offline, standard-library-only and reads
metadata/verdicts; it cannot run tasks or upload. It recomputes decisions rather
than accepting a caller's `valid`/`passed` summary. Missing evidence fails closed.
`official/probes/test_promotion_gate.py` provides wholly synthetic schema examples.

From this workspace, use:

```powershell
.\.venv-kaggle\Scripts\python.exe official\probes\promotion_gate.py --plan <plan.json> --evidence <evidence.json> --archive <submission.zip>
```

All artifact references are workspace-relative `{path, sha256}` pairs. Plans and
evidence use schema 1; see the gate's module documentation and synthetic fixture.
The gate validates consistency and hashes, not the truth of human attestations.
Qualified capture/adjudication is still required; do not fill unknowns with true.

Only after a READY result AND separate authorization:

```powershell
.\.venv-kaggle\Scripts\python.exe official\probes\submit_qualified_candidate.py --plan <plan.json> --evidence <evidence.json> --archive <submission.zip> --authorize-sha256 <exact-archive-sha256>
```

This wrapper reruns the gate before constructing the API client, writes an
exclusive attempt receipt, checks quota/duplicates/pending state and submits once.
Uncertain upload responses require read-only reconciliation, never an automatic
retry. Historical direct upload scripts are not current entry points. These are
workspace workflow controls, not an account-level prohibition on manual uploads.
The separate coding-manager orchestrator is not changed by this work; its results
must be exported/adapted and checked before this workspace treats them as qualified.

## Exploratory exceptions

Normal submission requests follow the gate. If there is a specific reason to
test before qualification, present the exact missing gates, archive, quota cost,
bounded learning question and interpretation first, and obtain explicit approval
for that exception. An exception must live in a separate auditable workflow;
there is deliberately no `--force` or waiver switch on this gate/uploader.
Exploration never authorizes promotion. Availability of a daily slot is not an
experimental hypothesis, and a negative result must not trigger prompt chasing.
