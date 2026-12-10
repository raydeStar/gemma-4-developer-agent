# Public contract recovery and eligibility reconciliation

**The public behavior targets are now clear enough to identify a reproduction gap. Candidate admission and validation eligibility remain unmet.** We recovered original-body prose for the two public issue links already supplied to the consumed Rich tasks, with source/code/solution content removed before review. We did not open comments, linked PRs, commits, patches, tests, attachments or screenshots. This closes the vague-task-title gap at the behavior-class level, not the full evaluator contract.

## What the original reporters required

**Rich 4006:** the reported regression is a hang when printing a string that contains ANSI escape sequences. Prior behavior printed without hanging; correct automatic ANSI styling was not the required behavior. This supports a bounded public-operation termination check, while leaving full Unicode/grapheme semantics and exact configuration unqualified. [Original Rich issue 3958](https://github.com/Textualize/rich/issues/3958)

**Rich 3934:** the reported regression is an unwanted newline after a live display becomes empty. The use case removes completed progress renderables until the group is empty. The public prose distinguishes this from an arbitrary object being rejected as unrenderable; exact mode/configuration and terminal-screen details remain unqualified because code and screenshots were removed. [Original Rich issue 3796](https://github.com/Textualize/rich/issues/3796)

`contracts.json` records these bounded targets, their limitations and source identities. `public-issues.json` is a research source capture, not promotion-gate evidence or an instruction bundle. It binds one successful HTTP request per issue, response/body hashes, timestamps, ETags and redaction hashes. Raw bodies and removed content were not saved. No expected patch, test predicate or task-specific case was inserted into a candidate.

## What the preserved agent probes covered

The static map covers Rich 4006 first/repeat and Rich 3934: three existing runs on two distinct Rich tasks. It analyzes recorded agent-generated Python files, heredocs and inline Python only; it neither executes them nor reconstructs the formal suite or repository source.

- Neither recovered Rich 4006 probe set contains an actual ANSI escape literal. The probes exercise related zero-width/Unicode cases, including the already-recorded disabled case, temporary literal-escape drift and late timeout. Related inner-function failures can be useful evidence, but do not prove coverage of the public Console-level regression. ANSI input constructed dynamically or covered inside the formal suite remains UNKNOWN.
- Rich 3934's recorded generated probe forms contain no Group constructor, including alias-aware detection. Its unsupported-list exceptions do not establish the empty-group final-newline regression. A completed visible exception therefore cannot be treated as the faithful issue predicate simply because it happened before the turn limit.
- Rich 4006 first still passed 56 local tests before task FAIL. Rich 3934 still has a final source edit followed by a budget-rejected recheck. These historical outcomes and the prior counterexamples remain unchanged; the new issue prose does not retroactively diagnose the exact verifier failure.

`contract-probe-map.json` binds all event references and derived call/literal flags. A missing syntactic feature is not proof that every possible runtime path lacks that feature. It is a concrete limit of the inspected probe forms.

## Metadata eligibility result

The known workspace ledgers and current exclusion sources are reconciled. Filename discovery in experiments, benchmarks and official/probes identifies no preexisting eligibility/attestation-shaped export in the searched scope. This is not a claim that none exists elsewhere.

Only identity/repository fields from three historical manifests were used: candidates-v2, dev-v1 and dev-v2. Their union contains **14 distinct task IDs across four repositories**. **Ten are already consumed or currently excluded.** Four are not eliminated by those particular records, but absence from those records is not a freshness or holdout attestation. No task content was opened or task ID reserved.

**Zero tasks are qualified for fresh validation from these metadata sources.** All lack reviewer-bound complete source reconciliation and opaque holdout exclusion. The four noneliminated metadata identities are also fewer than the minimum six-task cohort. Their historical selection/source fields do not establish current eligibility. The old manifests remain historical; an excluded ID appearing there is not restored to eligibility. Holdout-v1 was not opened.

`eligibility-reconciliation.json` preserves every source hash, identity-level blocker and search-scope limit. `all_possible_sources_reconciled` remains false; no unknown was replaced with a true attestation. Existing metadata is useful for exclusion, not sufficient for validation admission.

## Admission addendum and the remaining evidence boundary

The unchanged diagnostic-evidence checkpoint is reassessed with the frozen rubric:

| Dimension | Previous | Current | Why |
|---|---|---|---|
| Direct evidence | 2 | 3 | Probe/contract mismatch is observed in both distinct failed Rich tasks |
| Independent corroboration | 2 | 3 | Original public bug reports establish behavioral targets independently of model output |
| Shippability and parity | 3 | 3 | Generic instructions and existing tools are legal; exact behavior and current runtime fidelity are unqualified |
| Risk-adjusted value | 2 | 2 | Additional checks consume scarce time/turns; target-model gain is unmeasured |
| Generalization | 2 | 2 | All failed tasks remain Rich; no disjoint intervention benefit exists |
| **Total** | **11/25** | **13/25** | Still below admission, with dimensions below 3 |

These are evidence grades, not probabilities. The strongest prior budget hypothesis also remains 13/25. `admission-addendum.json` binds the old 11-point assessment and the new independent sources; earlier decisions are preserved rather than rewritten. No candidate has been selected or implemented after this assessment.

Under the unchanged rubric, 0–13 is stop. The remaining gaps are now specific: **independent evidence of a beneficial target-model intervention**, and **a trustworthy metadata-only fresh-validation export with complete consumption/exclusion review and opaque holdout exclusion**. Further reclassification of these same runs cannot manufacture either. A future research proposal must name genuinely new evidence and pass admission before any separately authorized GPU screen; no exploratory exception is assumed.

## Verification and preservation

Thirteen new synthetic CPU tests pass: ten sanitizer/PR-rejection/metadata-attestation controls, then three probe-map controls for constructor aliases, comments versus calls, and actual ANSI versus literal escape labels. Actual recovery was two read-only public API requests with no automatic retry. Historical commands were not run.

Final preservation verifies the 91 original protected files, 69 runtime-audit artifacts, 35 downstream-study artifacts, 13 targeted-review artifacts and both prior manifests, plus the 56 frozen inventory source references. Policy, rubric, B00, ledgers and prior conclusions remain unchanged. No inference, service, Docker task, fresh task, evaluator, dependency upgrade, upload or separate-project edit occurred. The manifest binds every new artifact and the source receipts.
