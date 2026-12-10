# Post-E10 B00 localization trajectory audit

Date: 2026-09-26 UTC  
Decision: **INSUFFICIENT_EVIDENCE**

## Executive finding

Preserved B00 traces do show the proposed sequence:

> issue clue → initial search/read → repository identifier/path → reformulated search → implementation file

The strongest example is `fastapi_12942`. In both its qualified PASS runs, a read of dependency-analysis code exposed `field_annotation_is_scalar`; a file-scoped search missed; a broader search for that same repository-derived identifier found `fastapi/_compat.py`; B00 then read and edited that file. The first run is recorded at `events.jsonl:L69-L79`, and the selective repeat at `events.jsonl:L350-L361`.

That observation does **not** justify E11 yet. No permitted exported reference-edited-file labels exist for the audited B00 cohort, so reference-target contact, first reference read, Hit@K, macro Recall@K, and reference creation mode are all `UNKNOWN`. The observable proxy—contact with an eventually agent-edited existing file—is not gold localization. Under that proxy, four of seven PASS runs reached their eventual implementation file directly from issue wording, while three of seven used a clear repository-grounded reformulation. The three adaptive PASS runs are all FastAPI runs and include an exact repeat of one task. This is recurrence, but not disjoint evidence of a prompt-only opportunity over B00.

The failure-stage evidence pushes in the same cautious direction. The existing validated taxonomy says three of four unique permitted B00 failures, representing four of five failed runs after the selective repeat, made a relevant source edit and then failed downstream. Three of five failed runs also already exhibit grounded refinements. A localization prompt aimed at those runs would be treating the wrong stage unless it changed ranking quality, diagnosis, or stopping behavior—and this audit has no evidence that it would.

No E11 design note is produced because the decision is not `SUPPORTED_FOR_STATIC_DESIGN`.

## Frozen scope and identities

The pre-interpretation inventory is `inventory.json`. It was frozen before the detailed extraction and contains hashes for every selected trace, metadata record, receipt, and run manifest.

- Exact B00 agent: `submissions/e0-neutral/agent.yaml`
- Agent SHA-256: `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`
- Evaluator SHA-256: `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`
- Runtime profile: `google-qat-q4_0-llamacpp-b11146-cuda12-32k-f16kv-host-sampling-qat-mtp3`
- Main model SHA-256: `179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b`
- Draft model SHA-256: `53c6d04fd0d2add103ec63c4122a98e0be57fbf1995038689236481805b4a970`
- Server SHA-256: `7b886298b688509ced3e92b420edd57dd3d665da72c1fc207d7a537be5870352`
- Evidence scope: local GGUF/MTP proxy only; no hosted-runtime inference occurred.

The valid comparison population is 12 runs over 9 unique tasks:

| Stratum | Runs | Unique tasks | PASS | FAIL |
|---|---:|---:|---:|---:|
| Permitted dev-v2 first pass | 9 | 9 | 5 | 4 |
| Predeclared selective neutral repeats | 3 | 3 repeated tasks | 2 | 1 |
| Combined comparison population | 12 | 9 | 7 | 5 |

The repeats are not independent validation. `fastapi_12942`, `rich_4006`, and `rich_4077` each appear twice. One historical `fastapi_14356` run is retained separately as `ERROR`, not FAIL, because the prior adjudication marked its missing-dependency verifier environment invalid. The `rich_3894` PASS is retained separately as calibration-only. Neither enters the success/failure comparison.

No selected run is labeled incomplete or unverified. Curated comparable traces are absent for several exact-B00 quick/diagnostic records; they remain coverage gaps and were not reconstructed from raw HTTP. The hosted Kaggle run is not used as trajectory evidence.

## Exclusions and contamination control

The audit excludes `fastapi_14482`, `fastapi_14953`, `fastapi_15661`, `requests_6757`, `requests_6644`, `rich_4076`, `rich_3905`, plus `fastapi_11355`, `fastapi_14512`, `requests_7505`, `requests_7427`, `rich_3535`, and `rich_3278` from the existing ledger. The `fastapi_14482` quarantine was not reopened. The four-task holdout was not selected or read.

No raw reference patch, `test_patch`, external issue/PR page, evaluator internal, hidden test, task verifier, or fresh task was opened. Historical trajectory commands were treated only as text and never executed.

## Method and audit tooling

`extractor.py` is an offline standard-library parser. It accepts only the paths frozen in `inventory.json`, verifies 56 input hashes, and emits `events.jsonl` and `summary.csv`. It does not execute trajectory commands. Its receipt is `extractor-receipt.json`.

Nine synthetic tests passed before the final real extraction. They cover issue/tree separation, observation parsing, event classification, evidence-source pivots, `H` versus hallucination, exact repetition, conservative base-existence inference, mixed grounded/unsupported queries, and observable test/docs/config/import/caller/dependency inspection facets. The receipt is `synthetic-test-receipt.json`.

Provenance labels are conservative:

- `I`: term visible in the original issue before the query;
- `T`: term/path visible in the pre-action tree or a previous path listing;
- `R`: term visible in a previous repository search/read result;
- `X`: term visible in previous execution/test output;
- `H`: apparent model hypothesis with no observed source;
- `U`: source ambiguous because the captured argument is malformed or incomplete.

Generic known paths do not sanitize an invented identifier. Such searches are labeled `mixed_grounded_and_unsupported`. Seven malformed/ambiguous tool arguments occur across `rich_3772` and the first `rich_4077` run; they remain visible and are not silently repaired.

The extractor distinguishes an incidental path in the initial large tree from a search hit, targeted read, and edit. Initial-tree presence alone is never counted as targeted contact.

## Aggregate observable events

Across the 12 valid comparison runs, the extractor recorded 374 tool events:

- 62 searches, including 18 zero-result searches and 0 mechanically noisy searches;
- 88 targeted reads across 31 per-run distinct-file counts;
- 87 historical test/execution events classified as test executions;
- 325,460 measured UTF-8 bytes of visible observations;
- 99,882 measured completion tokens and 5,231,496 measured total tokens.

No cost figure is estimated in those totals. The byte and token fields come directly from preserved traces. They measure local trace volume, not hosted cost.

PASS versus FAIL is not a clean efficiency story:

| Outcome | Runs | Searches, mean | Zero searches, mean | Targeted reads, mean | Observation bytes, mean | Completion tokens, mean |
|---|---:|---:|---:|---:|---:|---:|
| PASS | 7 | 6.29 | 2.00 | 7.71 | 27,260 | 6,874 |
| FAIL | 5 | 3.60 | 0.80 | 6.80 | 26,928 | 10,352 |

These are descriptive, selective-sample measurements. They do not establish that more searching causes success.

## Research questions

### A. Do repository-derived reformulations precede useful discovery?

Sometimes, repeatedly—but not predominantly under the only available observable proxy.

Using first contact with an eventually agent-edited existing implementation file, not a reference target:

- **3/7 PASS runs** show a clear repository-grounded reformulation before contact: `fastapi_14356` and both `fastapi_12942` runs.
- **4/7 PASS runs** reach the eventual implementation file through an issue-direct read/search path: `fastapi_14786`, `fastapi_14794`, and both `rich_4077` runs.
- At the unique-task level, that is **2/5 adaptive** versus **3/5 issue-direct** successful tasks.

The strongest adaptive chain is `fastapi_12942`:

1. B00 reads `fastapi/dependencies/utils.py` (`events.jsonl:L69-L70`).
2. It searches the repository-derived identifier `field_annotation_is_scalar` in that file and gets zero results (`L71`).
3. It broadens the same identifier to `fastapi/` and discovers `fastapi/_compat.py` (`L72`).
4. It reads that file (`L73-L78`) and edits it (`L79`).
5. The qualified run passes.

The selective repeat shows the same observed sequence at `L350-L361`, although several zero results there are caused by malformed shell quoting before the corrected/broadened searches. The repeat strengthens trace recurrence for this task; it does not establish generalization to a new task.

`fastapi_14356` supplies a distinct path-correction example. An unsupported search targets nonexistent `fastapi/dependencies.py` (`L7`); B00 lists `fastapi/` and `fastapi/dependencies/` (`L8-L9`); later a scoped search discovers `fastapi/dependencies/utils.py` (`L12`), followed by a targeted read (`L13`) and eventual edit (`L28`).

### B. What follows zero-result or noisy searches?

There are 18 zero-result searches and no mechanically noisy searches. Manual review of the next localization action gives:

| Next-action class | Count | Zero-result event references |
|---|---:|---|
| Evidence-source pivot to listing/read | 4 | `L7`, `L57`, `L170`, `L342` |
| Grounded refinement or grounded scope/path change | 7 | `L10`, `L71`, `L165`, `L167`, `L344`, `L353`, `L370` |
| Repeated/corrected variant of the same query | 5 | `L59`, `L64`, `L345`, `L348`, `L352` |
| Unsupported paraphrase | 1 | `L56` |
| Abandonment/ambiguous malformed continuation | 1 | `L184` |

This classification is about observed sequence, not hidden intent. For example, `L56 → L57` substitutes `get_endpoint_params` for the unobserved `get_request_params`; both identifiers are `H`, so it is unsupported paraphrase even though the directory is known. Conversely, `L71 → L72` preserves a symbol actually seen in repository output and broadens only its scope.

### C. Do failures already use the proposed behavior?

Yes. **3/5 failed runs** and **3/4 unique failed tasks** contain grounded refinements after repository evidence: `rich_3935`, `rich_3772`, and `rich_3934`. The two `rich_4006` failures do not need reformulation to localize: the issue names `split_graphemes`, and the first search finds `rich/cells.py` immediately (`L101-L102` and `L312-L313`).

Formalizing adaptive reformulation could plausibly reduce unsupported guesses or encourage a scope/path pivot after a zero result. This audit does not show that it would improve those failures:

- `rich_3772` performs multiple broaden/refine cycles, reads `rich/traceback.py`, edits it, and fails (`L154-L188`).
- `rich_3934` follows implementation reads through `live.py`, `live_render.py`, and `console.py`, edits existing source, and fails (`L235-L270`).
- `rich_3935` starts with an issue-direct `Padding` search, reads `rich/padding.py`, then performs five grounded refinements but submits only scratch files (`L115-L153`). Without reference labels, the audit cannot say whether the missed repair required a different implementation file or better diagnosis of one already read.

### D. How many failures reach the relevant implementation file but fail downstream?

The strict reference-target count is **UNKNOWN** because no permitted reference-file labels are available.

The independent existing failure taxonomy supplies a coarser, already-validated answer without claiming reference-fix knowledge:

- `rich_4006`, `rich_3772`, and `rich_3934` are labeled “relevant source edit, incomplete or wrong fix.”
- `rich_4006` repeats with the same category.
- Thus **3/4 unique valid failure tasks** and **4/5 failed runs** reach and edit a relevant library source file, then fail in diagnosis, implementation completeness, testing, regression control, or termination.
- `rich_3935` is the remaining scratch-only failure.

The exact downstream substage is not uniformly isolated, so those categories must not be converted into a finer causal claim. They are enough to reject “localization is the dominant B00 failure mode” as an established result.

### E. Is the useful behavior cross-repository and cross-task?

The behavior occurs in both FastAPI and Rich traces, but the **successful** clear reformulation cases are concentrated in FastAPI. The two FastAPI tasks are `fastapi_14356` and `fastapi_12942`, with the latter repeated. Rich supplies direct successes and adaptive failures, not a disjoint adaptive-success replication.

Therefore:

- behavior recurrence: observed across two repositories;
- successful recurrence: two FastAPI tasks, one repeated;
- independent cross-repository benefit: not established;
- new-file/configuration task coverage: not established.

### F. Does E10 miss adaptive behavior B00 already performs?

Yes. E10 is a static, hand-coded CPU retriever. Its frozen lexical query and same-file scaffold cannot incorporate an identifier first observed in a later source read or execution output. The `fastapi_12942` chain is concrete evidence of adaptive behavior that E10's proxy does not model.

That proxy gap does not establish E11. A hand-coded retriever measures retrieval feasibility. It does not show that Gemma will follow a prompt-only policy, that the policy improves over B00's existing adaptive behavior, or that any extra search cost will be repaid.

E10's exported gold paths are all Python files, so its six-task misses are not explained by a non-Python extension filter. The permitted E10 receipts do not export complete base-snapshot existence for every gold path or prove whether every script/automation directory was indexed. Consequently, the three E10 top-three misses cannot safely be partitioned into “excluded directory,” “new file absent from base,” and “ranked existing file too low.” Those causes remain unresolved. E10's frozen score and denominators are unchanged.

## Reference labels, contacts, and creation modes

Every reference-file metric in `summary.csv` is `UNKNOWN`. No agent-edited path has been relabeled as a reference target.

For descriptive context only:

- 11/12 comparison runs make targeted contact with an eventually agent-edited file whose pre-edit existence is directly confirmed by a read, search/listing result, or first successful edit.
- `rich_3935` is the sole run with no confirmed existing agent-edited source file; its saved patch is scratch-only.
- Agent-patch creation mode is `existing_only_confirmed` for 4/12 runs and `mixed_or_unknown` for 8/12. No path is called newly created merely because it is absent from the depth-limited tree.
- Reference task type—existing-file, new-file, mixed, or unknown—is `UNKNOWN` for all 12 runs.

The initial repository tree is provenance (`T`), not proof that B00 understood a listed file to be the target. Only later searches, reads, and edits are counted as contact.

## Representative supporting and contradicting chains

### Supporting: repeated adaptive discovery

`fastapi_12942` PASS, first run:

`dependencies/utils.py` read (`L69-L70`) → repository-derived `field_annotation_is_scalar` scoped search returns zero (`L71`) → same symbol broadened to repository scope hits `_compat.py` (`L72`) → targeted reads (`L73-L78`) → source edit (`L79`) → qualified PASS.

`fastapi_12942` PASS, selective repeat:

`dependencies/utils.py` read (`L350-L351`) → malformed then corrected scoped searches (`L352-L353`) → repository-wide same-symbol search hits `_compat.py` (`L354`) → targeted reads (`L355-L360`) → source edit (`L361`) → qualified PASS.

This supports observed sequencing. It does not prove that a prompt instruction caused the success or that the run would have failed without reformulation.

### Contradicting: localization reached, repair still failed

`rich_4006` names `split_graphemes` in the issue. Both runs search that exact identifier, immediately find and read `rich/cells.py`, edit it, test, and still fail: `L101-L110` and `L312-L334`. The prior taxonomy independently labels the source edit relevant but incomplete/wrong. A reformulation policy has no demonstrated target to improve here.

### Contradicting: direct localization succeeds

`fastapi_14794` provides `analyze_param()` in the issue. Its first search finds `fastapi/dependencies/utils.py` (`L82`), followed by reads and an edit (`L85-L87`), then PASS. `fastapi_14786` starts with a targeted read of `fastapi/security/utils.py` and requires no search at all (`L34-L48`). Mandatory reformulation would be overhead for both.

## Conservative confidence rubric

The rubric is reapplied to the proposition “a specific prompt-only adaptive reformulation policy has a plausible improvement opportunity over B00,” not merely to the proposition that adaptive searches exist.

| Dimension | Score | Rationale |
|---|---:|---|
| Direct evidence | 2/5 | The sequence recurs, but no permitted gold contacts or B00-versus-policy control exists. |
| Independent corroboration | 2/5 | Two FastAPI success tasks and one exact repeat; Rich shows behavior but not independent benefit. |
| Shippability and parity | 2/5 | Prompt-only is legally plausible, but no exact E11 candidate was designed or compiled in this job. |
| Risk-adjusted value | 2/5 | B00 already adapts; many failures are downstream; added search/context cost is unmeasured. |
| Generalization | 2/5 | Clear adaptive successes are repository-concentrated and creation-mode coverage is unknown. |
| **Total** | **10/25** | Low confidence / stop. |

Even 18/25 with every dimension at least 3 would not authorize inference in this job. The actual score is below that threshold in any case.

## Decision and next permitted action

**INSUFFICIENT_EVIDENCE**

Another localization candidate is not warranted for behavioral qualification now. A further static evidence pass is warranted only if it closes the label gap rather than inventing another heuristic.

The exact next permitted action is:

> Obtain or locate a contamination-safe, path-only export of already-permitted reference-edited files plus base-snapshot existence flags for the frozen nine-task B00 cohort, hash it, and rerun this same offline audit without opening raw patches or fresh tasks.

The minimum evidence required to reconsider E11 is:

1. reference-file labels for both valid PASS and valid FAIL traces;
2. existing/new/mixed reference task type from a trusted base-snapshot check;
3. enough disjoint tasks to show repository-derived reformulation precedes gold contact across more than one repository;
4. failures where gold contact occurs later than it plausibly could, rather than failures already known to be downstream;
5. only after that static gate, a separately authorized prospective B00-paired target-model protocol that reports Hit@K and macro Recall@K separately, with creation-mode performance separate.

## Operational closeout

B00, its six tools, model, sampling, limits, evaluator, `CONFIDENCE_RUBRIC.md`, E10 receipts (including the preserved scorer mistakes/corrections), historical trajectories, and all exclusion/consumption/quarantine ledgers remain unchanged. No E11 prompt, candidate, compile, package, inference, verifier, Docker task, download, Kaggle operation, or submission was performed. Unrelated projects and processes were untouched.
