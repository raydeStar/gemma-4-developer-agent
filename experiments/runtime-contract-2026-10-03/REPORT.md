# Official runtime contract comparison — 2026-10-03

The current public bridge/tool bundle improves five tested contracts, but still
fails four desired harness behaviors. B00 compiles with its retained six tools
under both profiles. This is CPU-only library and harness evidence: no Gemma
inference, repository task, verifier, hosted score, candidate admission or upload
occurred. The next useful investigation is the preserved downstream failure
audit, with these runtime identities and defects kept explicit.

## Results

The final, corrected r3 fixture ran the same 17 cases once per package profile in
fresh processes. Archived: **8 PASS, 9 FAIL, 0 ERROR**. Wheelhouse v28: **13 PASS,
4 FAIL, 0 ERROR**. Five cases change FAIL → PASS; none change PASS → FAIL. Counts
describe deliberately selected synthetic contracts, not an accuracy estimate or
competition wins. The small denominator remains small, however nicely dressed.

| Desired contract | Archived | v28 | Observed boundary |
|---|---|---|---|
| Compile unchanged B00 | PASS | PASS | Actual compiler, fake registered model; model, six tools and configured generation preserved |
| Enable thinking without input mutation | PASS | PASS | Actual bridge forwards enable_thinking and clones the input |
| Explicitly disable thinking | PASS | PASS | Actual bridge forwards false |
| Forward positive numeric thinking budget | FAIL | PASS | 4096 reaches extra_body.thinking_token_budget in v28 |
| Hide thoughts while retaining positive-budget generation | FAIL | FAIL | include_thoughts=false still takes precedence and disables generation |
| Thought plus visible-text round trip | FAIL | PASS | Actual ADK conversion plus bridge patch retains the outgoing reasoning alias and visible answer |
| Thought plus tool-call round trip | FAIL | PASS | Same conversion preserves reasoning alias, call ID and decoded arguments |
| Completion inputs, seed and nullable integer schema | FAIL | PASS | Actual serializer forwards seed 17, reasoning and integer/nullable normalization |
| Normal read and patch submission | PASS | PASS | Actual ADK dispatch/general harness, synthetic sandbox file and diff |
| String-valued numeric read arguments | FAIL | PASS | "1"/"2" returns the intended two-line file slice in v28 |
| Malformed optional argument recovery | PASS | PASS | FileReadError is a tool response, then scripted submit succeeds |
| Missing required argument recovery | PASS | PASS | ADK returns a missing-filepath tool error, then scripted submit succeeds |
| Unknown tool recovery | FAIL | FAIL | ADK raises, general harness ends the run |
| Retain submitted patch across an exception | FAIL | FAIL | Context holds the patch, returned patch is empty after a later unknown tool |
| Turn-limit termination and fallback | PASS | PASS | Two root LLM calls, terminal error, synthetic fallback diff returned |
| Prompt termination at tool limit | FAIL | FAIL | Tools stop at two counted calls, but root flow consumes five model calls |
| Compaction and usable continuation | PASS | PASS | Five fake summaries enter subsequent actual ADK requests; marker survives and submit succeeds |

Raw observations, errors, source paths, package hashes, fake requests and trace
entries are in [archived-r3.json](archived-r3.json) and [v28-r3.json](v28-r3.json).
[analysis.json](analysis.json) binds the receipts and decodes the transport
details. None of these FAILs is a task-level loss.

## Version labels hide a material source change

Public acquisition was pinned to
[official wheelhouse dataset version 28](https://www.kaggle.com/datasets/metric/gemma-4-developer-agent-wheelhouse/data).
Only three small Python wheels were acquired into this folder; no existing
environment was installed into or upgraded. The API metadata and hashes are
retained in [acquisition.json](acquisition.json).

| Package | Archived identity | v28 identity | Python files changed |
|---|---|---|---:|
| adk-submission | 0.2.11 | 0.2.12 | 5 |
| SWE-gemma | 0.2.7 | 0.2.7, different bytes | 10 |
| Google ADK | 1.36.1 | 1.36.1, identical wheel bytes | 0 |

SWE-gemma's ten changed files include tool factories, argument coercion, edit
handling, context and graph utilities. Therefore the two profiles compare both
bridge and tool-package wheels. They do not isolate every difference to the
adk-submission version bump. Package/member hashes and the complete public source
delta are in [source-comparison.json](source-comparison.json) and
[public-source-diff.txt](public-source-diff.txt).

The executable normal-read observation also exposes an envelope change: archived
ADK FunctionResponse.response contains `{"result": "<JSON string>"}`; v28 contains
the tool's structured status/file/content dictionary directly. The trace's
unwrapper makes both look similar, so the fake model's actual request was
captured as well. The numeric-string improvement follows the new coercion at
[workspace.py](public-sources/v28/workspace.py), lines 58 and 110; structured
tool returns follow the factory at line 298. The reasoning/schema changes are
in [generation.py](public-sources/v28/generation.py), lines 65, 80 and 129.

Exact wheel SHA-256 identities:

| Wheel | SHA-256 |
|---|---|
| Archived adk-submission 0.2.11 | 215303ef0c2b784252a357742106a107d822f02e8ab02ad5b8e328d1ffd69857 |
| v28 adk-submission 0.2.12 | 077c438c426e625b9f722081694e1d32856e6f7e932ef625002fc4a11aabdc10 |
| Archived SWE-gemma 0.2.7 | d6f438cd6777089ac948b423a79310f2aca6decabfd031c43855594b7726a3a5 |
| v28 SWE-gemma 0.2.7 | 27a2f60f8db46c8fef5defc16df722dac0402446c9a6252e7e6b4c280e843c81 |
| Both Google ADK 1.36.1 wheels | 1a2f6868c509e3151fb0de3575a7d18b45c338be86f420924dad74e7193631a0 |

## Four unresolved contracts and an accounting gap

**Unknown tools remain fatal.** The actual ADK dispatcher tries error callbacks
and rethrows if none supplies a response. The current public general runner
does not make this recoverable. See [functions.py](public-sources/shared/functions.py),
line 490, and [agent_runner.py](public-sources/v28/agent_runner.py), line 799.
This is an unchanged defect in the tested configuration, not an update regression.

**A submitted patch can be lost on that exception path.** In both profiles,
submit_patch stores the complete synthetic diff in context. A subsequent unknown
tool raises before line 758 copies it to the returned agent_patch; the generic
exception handler then returns the initialized empty value. The entire public
agent_runner.py is byte-identical between these wheel profiles. This fixture
does not establish how often real Gemma runs trigger the path, or whether the
hosted scorer adds another capture boundary.

**The tool limit prevents further tool work but does not stop inference promptly.**
With tool_calls=2, the two allowed reads execute; later tool requests receive
budget errors. The scripted inner ADK flow still makes five root model calls
before the outer harness records exhaustion. See agent_runner.py lines 521 and
650. The desired cap in the predeclared fixture was at most three root calls.
No real inference cost was incurred or estimated from fake usage values.

**include_thoughts=false still disables reasoning generation.** Even with a
positive 4096 budget, both tested bridges forward enable_thinking=false.
In v28 this precedence is explicit at generation.py line 292. B00 retains
include_thoughts=true, so this probe does not identify a B00 setting to change.
It also does not test whether vLLM accepts or enforces a positive budget.

**Compaction works in this synthetic continuation, but accounting is incomplete.**
Each profile has six root fake-model requests plus five summary requests.
Context counts six root calls. All six root requests retain KEEP_MARKER;
requests 2–6 also contain the fake summary marker. The harness trace records
zero compaction events even though the summary calls and resulting requests are
captured independently. This is a visibility gap and an observed separation of
root/summary counts. A scripted summary cannot prove real summarization fidelity,
semantic repair quality or safety near actual context limits.

## Fixture history, controls and limits

[PLAN.md](PLAN.md) was recorded before source comparison and execution;
[PLAN_ADDENDUM.md](PLAN_ADDENDUM.md) added the discovered same-version SWE-gemma
comparison before the synthetic cases ran. Both are hash-bound in the receipts.

The first attempt stopped before cases because its subprocess guard was a
function where MCP's import annotations require a subscriptable class. The
original bytes and [bootstrap-error-r1.json](bootstrap-error-r1.json) are retained.
The paired r2 runs completed but the fake omitted copy_from and read the wrong
trace property. Their receipts/logs remain intact. The documented
[fixture correction](FIXTURE_CORRECTION_R3.md) supplies only the declared toy text,
captures actual trace entries and decodes JSON for semantic comparisons. R3 is
the corrected paired result. These are fixture repairs, not candidate edits,
selective winner repeats or relaxed product expectations.

Both r3 profiles use Python 3.12.14 and the same existing read-only WSL dependency
environment: Google ADK 1.36.1, GenAI 2.11.0, LiteLLM 1.102.1, Pydantic 2.13.5 and
adk-eval-core 0.1.0. Every Python source member in the installed ADK, GenAI and
adk-eval-core distributions was checked against its archived public wheel:
**1,068 members matched**. Imported bridge/general-runner paths point into the
selected archived or v28 wheel respectively. LiteLLM and Pydantic versions are
held fixed here; this is not a qualification of the entire hosted dependency
image, vLLM binary, driver, tokenizer or model service.

The actual compiler, ADK runner, tool dispatcher, bridge converters, compaction
manager and public general harness execute. All sandbox preparation/start/stop
and file/diff responses are synthetic, and the only registered provider is a
scripted BaseLlm. TCP and subprocess execution are blocked inside probes; no
blocked operation was attempted. No Docker call, real command, model inference,
task verifier, fresh-task selection or benchmark runner was launched. Fake
usage tokens are fixtures, not resource measurements.

The closeout [manifest.json](manifest.json) binds the new artifacts and rechecks
all **91 restart-protected files**, including B00, the evaluator, archived ZIP,
policy, rubric and historical evidence. All remain unchanged. The separate
coding-manager project and its jobs were not touched.

## Next decision

Keep B00 retained. Use the current wheel hashes as a separate runtime identity
for future comparisons; never treat SWE-gemma's 0.2.7 label as sufficient binding.
Do not promote these fixture improvements into solve-rate claims.

Next, audit the already-preserved failed traces by downstream stage: target
inspection → edit → local check → submitted diff → recorded outcome. Attribute
only observed events and preserved result metadata; consult exclusions first,
and do not open gold/test patches, hidden tests, holdout content or quarantined
task material. In particular, check whether any consumed run actually exhibits
the unknown-tool/capture path before claiming it explains historical losses.

Only after that audit should one intervention be proposed. A harness-side
recovery idea would need a separately versioned comparison if it changes the
retained evaluator, and must be checked against what a competition submission
can actually control. An agent-side hypothesis still needs the frozen rubric
and separately authorized paired screen, exact repeat and disjoint validation.
This environment study supplies no hot-run or upload authorization.
