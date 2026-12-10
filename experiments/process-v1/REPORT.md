# Promotion process hardening — 2026-09-28

## Outcome

Implemented an offline qualification gate, a separately authorized one-attempt
upload wrapper, and workspace operating rules. **B00 remains retained. No new
candidate was qualified, promoted, run, packaged, or uploaded during this work.**

The experiment-loop skill supplied the paired-control, exact-repeat, disjoint
validation and resource-accounting discipline. The unchanged confidence rubric
is an admission check, not behavioral qualification.

## Why this was needed

The exact grounded-repro-v1 candidate had four successful local candidate runs
against two baseline successes, but those were only **two exposed tasks, each
repeated twice**. Rich supplied the only independently improved task; FastAPI
was a preserved success. There was no disjoint qualification for those exact
candidate bytes. A later modified candidate cannot donate its evidence to them.
One successful Rich run reached 40 calls with none of nine classified diagnostic
commands succeeding: an outcome win did not establish the proposed mechanism.
The local quantized runtime was also not hosted-runtime parity.

The dated hosted observation recorded in `candidate-status.json` is 0.05 versus
retained B00 0.12, with COMPLETE and no remote error. It was not refreshed during
this process work. This rejects promotion; it does not identify the causal reason
for the regression or expose hosted per-task trajectories.

Old quick-screen instructions also still named a subsequently quarantined task.
They remain preserved history, but the new root instructions explicitly prohibit
rerunning that panel and make current exclusion metadata authoritative.

## Changes

| Gap | New safeguard |
| --- | --- |
| Repeated runs mistaken for breadth | Distinct tasks, repositories, paired trials and stable task-level wins are separate counters. |
| Evidence borrowed across revisions | Exact candidate/control member hashes, runtime/evaluator identity and pre-run plan binding. |
| Small exposed screen treated as qualification | Screen/repeat followed by disjoint validation/confirmation, with design-task exclusions. |
| Wins hide losses or infrastructure errors | Zero paired losses; ERROR/INCOMPLETE/UNVERIFIED block a complete cohort, never become solver FAILs. |
| PASS treated as proof of mechanism | Attributed review with event references to both arms for each stable validation win, and counterexample review. |
| Behavioral improvement hides cost | Measured usage bound to run/trace receipts; 1.25x maximum per metric on every jointly solved pair. |
| Local proxy mistaken for hosted parity | Explicit fidelity limitations and a separate hosted-result decision. |
| Compilation or daily quota used as promotion rationale | Exact-archive qualification and compile receipts, separate authorization, no automatic promotion. |
| Upload ambiguity triggers duplicates | One exclusive attempt receipt, duplicate/pending/quota checks, no retry or final-selection changes. |
| Old instructions conflict with contamination rules | Root AGENTS.md directs future work through the policy; exclusion ledger reconciliation is mandatory. |

The normal path defaults to two screen tasks and six disjoint validation tasks,
each across at least two repositories and paired twice against B00. Validation
requires repeated wins on at least two tasks in two repositories, no losses and
at least two baseline-solved controls preserved. A full surviving minimum panel
would cost **32 agent runs** (8 screen, 24 validation); most candidates should
stop at a cheaper earlier gate. These are prospective operational defaults, not
a statistical power calculation. No such runs or task selections were made.
An affordable run budget and permission are still required before execution.

## Verification

Command (only the new synthetic suite, not old task-consuming experiment tests):

```powershell
.\.venv-kaggle\Scripts\python.exe -m unittest discover -s official/probes -p test_promotion_gate.py -v
```

**45 tests passed in 13.442 seconds.** All task IDs, traces, verifier results and
API responses in these tests are synthetic and temporary. Tests cover artifact
drift/tampering, duplicate/reused evidence, overlapping or exposed validation,
insufficient breadth, ordering, post-run plans, exclusion metadata, wrong
verifiers, contradictory native outcomes, protocol errors, cost regressions,
unsupported mechanism reviews, wrong archive results and upload safety. Fake
API tests exercise one upload, quota/pending blocks and uncertain responses;
they do not contact Kaggle.

The actual preserved 707-byte rejected archive was read offline. Its exact hash
is denied before legacy metadata is interpreted as prospective evidence:
`known-rejection-check.json`. This is a registry rejection test, not a fabricated
backfilled qualification plan. The synthetic suite independently verifies that
missing validation and a tiny repeated panel fail even without that registry.

Fifteen protected artifacts were SHA-256 checked before and after; all match.
See `protected-integrity.json`. This includes B00 agent/evaluator files, rubric,
E10 report/manifest/final score, audit exclusions, ledgers and the historical
candidate package/upload receipts and single-use upload script.

## Limits and remaining integration

- This is workflow enforcement at the new entry point, not a security boundary
  around the Kaggle account. Manual uploads and historical scripts still exist;
  the operating rules prohibit using them to bypass qualification.
- The separate coding-manager project and its active jobs were not modified.
  Before its next candidate can qualify here, its capture/export must produce
  the normalized, hash-bound evidence required by this gate. Current evidence
  must not be backfilled with invented pre-run attestations.
- Hashes establish identity and consistency, not the truth of human attestations
  about eligibility, complete runtime settings, compilation or mechanism. Those
  require qualified capture and review. Event references are checked against
  supplied target-model traces; this tool does not infer causal mechanisms.
- A complete scheduled cohort check cannot discover deliberately omitted runs
  outside the submitted inventory; independent append-only capture remains
  important. The policy requires every attempt to be retained and reconciled.
- Strong local evidence does not guarantee hosted generalization. Public-score
  improvement only opens promotion review; it is not automatic shippability.

## Next permitted step

Keep B00. For the next proposed mechanism, freeze the exact candidate, budget,
runtime identity and metadata-only eligibility plan; first ensure the capture
adapter can produce the required receipts using synthetic inputs. Request the
bounded screen separately. No inference is authorized by this report, and no
claim is made that a new candidate currently passes the gate.

No inference, model-server operation, Docker task execution, fresh task or
holdout consumption, reference/test-patch inspection, network request, download, live Kaggle
operation, submission or final-selection change occurred. Historical files and
the separate coding-manager project remain unchanged. The butler has fitted a
latch; he has not declared the next visitor trustworthy.
