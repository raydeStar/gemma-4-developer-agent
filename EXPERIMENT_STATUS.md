# Gemma 4 experimental foundation — end-of-sprint report

25 September 2026. **Measurement infrastructure is operational; E01 is rejected for this local GGUF/MTP proxy.** No training, holdout inference, Kaggle submission, or hosted Model Proxy spend occurred.

## Baseline

The qualified `benchmarks/dev-v2.json` freezes ten official development tasks, five FastAPI and five Rich, with a failing unchanged-snapshot control and passing reference-snapshot control for each. Four disjoint tasks remain sealed in `benchmarks/holdout-v1.json`. The first `dev-v1` FastAPI agent run was **invalid** because the local verifier could not collect tests; its raw ledger row and adjudication remain preserved and are excluded from these rates. The original competition assets and sandbox image were not modified. The derived local compatibility image and wheel/cache profiles are pinned in `benchmarks/sandbox-compat-v1.json`; this is not hosted-runtime qualification.

`B00-neutral`: **5/10 strict clean-verifier solves (50%)** on the qualified first pass. Median task time was **183.95s**; median completion tokens **7,662.5**; 77,315 total completion tokens across ten tasks. The 20 first-pass runs sampled a whole-GPU peak of **23,773 MiB used**, including desktop overhead. All 20 official CLI tasks, traces, verifier logs, patches, and cleanup receipts are preserved. The workspace has no initial Git commit, so ledger rows explicitly use `git_commit: null` plus source/model/config SHA-256 identities rather than inventing a commit.

## E01 result

The only agent-config difference was `max_output_tokens: 2048` versus B00's 16,384. Arms ran as adjacent pairs, alternating which went first. `E01-output-cap` solved **4/10 (40%)**. The four tasks both arms solved had median task time **156.22s capped versus 129.59s neutral** (about **20.6% slower** with the cap), and median completion tokens **6,451 versus 6,435**. All-run E01 median time of 142.97s looks lower than B00's 183.95s only partly because E01 had early terminal failures; it is not a valid cost win on jointly solved work. E01 had **8 continuation nudges versus 0**, three fatal malformed tool-JSON runs versus zero, and three task runs with at least one response at the 2,048-token limit. B00 also exhibited nonfatal tool-text filename pollution, so local tool-format quality is not exclusively an E01 problem.

The sole first-pass solve split, `rich_4077`, repeated under reversed arm order: **B00 PASS twice; E01 FAIL twice**. The capped trajectories changed `rich/console.py` or `rich/progress.py` while `FileProxy.isatty` remained failing; neutral edited `rich/file_proxy.py`. In two other predeclared pairs, B00 `rich_4006` remained unresolved and E01 repeated a fatal malformed tool-JSON stop; B00 `fastapi_12942` passed twice, whereas E01 went from a context-saturated PASS with three nudges to a **32,869-token request against a 32,768-token window** and no patch. The selected repeats are a stability check, **not** an unbiased new solve-rate estimate.

**Disposition: reject E01 for this local proxy; retain neutral.** The cap has neither preserved solves nor improved paired successful-task time, and it has introduced or coincided with meaningful recovery/tool-format risk. The data do not prove that the cap itself caused every malformed call: only one of four fatal JSON runs (including repeats) actually reached 2,048 tokens. Nor do local GGUF outcomes establish hosted CT behavior. Do not promote, train on, or submit the capped configuration.

## Failure distribution and patch quality

In the first pass, B00's five failures were three incomplete/wrong relevant-source fixes, one implementation-path mismatch, and one scratch-only/no-source patch. E01's six failures were three fatal tool-argument JSON errors, two incomplete/wrong relevant-source fixes, and one implementation-path mismatch. Budget exhaustion overlapped five first-pass runs; E01 context saturation occurred on one passing run and became a fatal overflow on its repeat. B00 `rich_3934` introduced an additional verifier failure beyond the unchanged control. The full overlapping counts, definitions, evidence and candidate interventions are in `FAILURE_TAXONOMY.md`.

Patch cleanliness must be evaluated separately from strict task resolution. Git-parsed patch paths reveal **nine tool-text-contaminated filenames across three first-pass runs**, including verifier-passing B00 and E01 trajectories; the original ledger's simple path extraction undercounts quoted filenames. `experiments/patch-audit-v2.json` preserves the 20-run audit; `experiments/repeat-v3/patch-audit.json` covers six repeats. Eleven first-pass runs have top-level scratch-file *candidates*; that flag is a review queue, not proof that every such file is invalid.

## Pathological trace and next experiment

The historical B00 `rich_3894` calibration exposed exactly 5,000 visible command-output characters, hiding a reconstructed trailing `Success` marker. The next official response repeated 8,121 standalone `...` lines and reached 16,384 tokens before a continuation nudge recovered a passing patch. The local fixture and caveat about reconstructing—not capturing—the original hidden tail are in `diagnostics/truncated-tool-output/`.

A bounded saved-prompt **raw** replay completed after the benchmark. Both requests reached their requested generation lengths. Instead of the original ellipsis loop, the 16,384-token response contained **8,134 consecutive nonbreaking spaces**, while the 2,048-token response contained **966**; the shorter output matched the long one's first 1,322 characters. The cap mechanically bounded this different repetitive continuation. Because the original seed was unavailable and this replay did not execute official tools or commands, it does **not** establish that clipped tool output caused the original loop or that E01 improves task outcomes. Receipt: `runs/truncated-loop-replay-20260925T215112688779Z/receipt.json`.

The highest-value **next** mechanism test is `E03-tool-call-fidelity.md`: hold model/prompt/tool/sampling fixed and compare the local MTP speculative assistant on versus off on frozen pre-failure tool-call prompts. This isolates whether the local runtime contributes to invalid JSON and tool-text filename contamination before changing agent instructions. It is a diagnostic proposal, not an implemented new arm; the no-MTP speed penalty is substantial and must be measured against task completion before any promotion. `E02-structured-tool-status.md` remains a legal-design candidate but is deprioritized because qualified development traces did not repeat the specific clipped-`Success` misunderstanding.

## Training readiness and hosted-parity risk

**Not ready for LoRA.** The local archive contains successful, failed, recovered and indexed pathological trajectories with task, model/config, tool/message trace, patch, verification, and source/license provenance. All are marked not training-eligible pending competition/Gemma permissions and a stronger repeated model-level failure case. The holdout is excluded. Ten development tasks across only two repositories and clear proxy/runtime tool-format defects are not a training basis.

**Hosted-parity risk remains high.** The measured runtime is a Google QAT Q4_0 GGUF plus locally derived matching assistant on pinned llama.cpp MTP3, not the competition's exact CT checkpoint/service. Local sandbox compatibility fixes make the verifier discriminate on these tasks, not emulate hosted inference. Kaggle's signed-in account showed $10/day and $100/month AI Models quotas with **$0 spent** in this investigation; its generic `gemma-4-31b-it` catalog entry does not establish access to the competition CT alias. `KAGGLE_MODEL_QUOTA.md` records the read-only routes and limits. No Kaggle task push, model call, token mint, or competition submission was made.

## Reproducibility and remaining boundary

The immutable first-pass schedule and hashes are in `experiments/campaign-v2/plan.json`, with exact paired metrics in `experiments/campaign-v2/analysis.json`. The repeat selection, reversed order and hashes are in `experiments/repeat-v3/plan.json`. Two earlier repeat-runner bookkeeping versions are preserved with `halt.json`: one failed run-name validation before inference; the next completed and ingested its first run, then stopped on a post-ingest reporting bug. The v3 plan includes that completed predecessor once and finished **6/6** repeat trials. No task was silently retried or overwritten. Five CPU contract tests passed, and final campaign/repeat status reports 20/20 and 6/6 ledgered runs. No holdout has been opened.

The next gate is the frozen E03 tool-fidelity diagnostic, followed by a new candidate only if it addresses a repeated failure without losing task throughput. Reserve holdout validation for a genuinely promoted candidate. Further token-rate tuning can happen later, as requested, but speed alone is not the present failure mode.

## E03 follow-through (2026-09-26 UTC; supersedes next-gate proposal above)

E03a's approximate raw-prefix screen did not support disabling MTP (closed
tool-call envelopes 6/6 on versus 5/6 off, with the off arm substantially slower).
E03b then qualified complete chat HTTP-body capture on one bounded development
task and reproduced the fatal ADK JSON error. The server response already had
malformed `read_file` arguments and repeated file-result metadata until the
2,048-token cap; the client was exposing an existing invalid envelope.

E03c confirmed that canonical `anyOf` spelling did not restore missing optional
integer types in this local renderer. E03d's separate scalar-plus-nullable
projection restored those declarations and passed integer/null canaries, but
both original and projected schemas failed at both frozen replay seeds (0/2
valid calls each). The schema-only rescue candidate is rejected; no task gain
or hosted parity is claimed. Neutral B00 and MTP-on remain unchanged.

Exact results, costs, limitations, cleanup and evidence are in
`E03_REPORT_2026-09-26.md`. The old benchmark runner's original SHA was restored;
capture is isolated in `official/probes/e03_capture_harness.py`. The next focused
diagnostic is route/format isolation using the newly captured failing request,
before a separate agent checkpoint experiment. No holdout or Kaggle submission
was consumed by these tests.

## E03e route gate (2026-09-26 UTC)

One verbose chat control reproduced the capped malformed call. E03e then
stopped before native/grammar-off inference because re-tokenizing its diagnostic
prompt lost five tokens. Offline vocabulary-only analysis explained all 88
removed spaces as pinned decoder punctuation cleanup: untouched template
17,886 tokens versus displayed prompt 17,881. Both preserve four CR characters.
This is a replay-construction trap, not proof of changed neural input or the
cause of the malformed tool call. Grammar ablation and exact raw/chat generation
parity remain untested. Keep B00/MTP-on and the original schemas unchanged.

`E03e_REPORT_2026-09-26.md` contains evidence and the corrected next gate: use
untouched-template token IDs, validate forward decoding/count, then require
constrained native/chat raw-token parity before comparing grammar-on/off.
25 CPU checks pass; owned model server is stopped; unrelated jobs preserved.

## E03f qualified grammar ablation (2026-09-26 UTC)

Corrected untouched-template IDs passed forward-decoding/offline parity.
Constrained native17 matched chat17's full raw text and token IDs; all native
prompt/settings gates and the final exact chat17 repeat passed. At both seeds,
grammar-on ran to 2,048 tokens in an unclosed metadata-key loop. Grammar-off
stopped at 39 tokens and closed the call, but still used invalid `start_line=164`
syntax (0/2 valid calls in either arm). Both arms share 36 initial generated IDs;
the first divergence is closure off versus metadata continuation on.

The grammar amplifies this runaway but does not cause the initial wrong
separator. Reject grammar removal as a standalone rescue; B00/MTP-on and original
schemas stay unchanged. Next is a separately frozen stricter argument-key
constraint diagnostic, not prompt tuning or wholesale grammar disable.
`E03f_REPORT_2026-09-26.md` records 6/6 generations, 8,270 completion tokens,
136.547s owned-runtime cost, preserved evidence, cleanup and limitations.
28 CPU checks pass. Server stopped, unrelated jobs preserved; no security
workflow, Kaggle operation, training or holdout use occurred in this experiment.

## E03g declared-key raw rescue (2026-09-26 UTC)

Eight actual vocabulary-only grammar-mask cases qualified a schema-derived
top-level argument-key constraint, preserving generic nested data. Original17
reproduced E03f's exact raw text/generated IDs before candidate inference; every
actual prefix and sampler gate passed. Both original controls ran to2,048 tokens
unclosed. Candidate17, candidate29 and exact17 repeat all emitted the same valid
closed39-token `read_file` call. Only the grammar request field differs. The
first divergence is original `=` versus candidate `:` after `start_line`.

Retain as diagnostic-lead-only:3/3 raw validity versus0/2 controls on ONE saved
development prefix. No candidate chat-envelope/ADK transport test, executed
tools, strict task gain or hosted parity is established. B00/MTP-on and original
schemas remain unchanged. Next is separately qualified prospective transport
integration before fresh bounded development-task evaluation or a full benchmark.

`E03g_REPORT_2026-09-26.md` records5 generations,4,213 completion tokens,
105.531s owned elapsed runtime, gates, costs, limitations and cleanup. Final
32/32 CPU checks pass; an initial single Windows10053 proxy-test error passed
both isolated and full rechecks without source changes (cause unproven).
Owned server stopped; port8001 free; unrelated jobs preserved. No security
workflow, Kaggle operation, download, training or holdout use occurred.

## E03h genuine chat/ADK transport gate (2026-09-26 UTC)

Transport-qualified diagnostic only. An isolated experimental server hook swaps
only the sampling grammar after ordinary chat templating; the original parser,
inference/backend DLLs, model, MTP and prompt are preserved. The original17
control exactly reproduced E03f raw text/IDs before candidate inference.
All candidate17/29/exact17-repeat genuine chat envelopes had valid JSON arguments
and passed the actual installed ADK response converter with exact call name,
arguments and per-response ID preservation (3/3 versus0/2 original controls).
Candidate raw text/IDs match E03g; every prefix/count/sampler gate passed.

This is NOT a supported upstream hook, full ADK Runner/tool execution, fresh
task solve, production promotion or hosted parity. No candidate submission was
changed. B00 neutral and E01 rejection remain intact. Next is per-request
integration across a fresh, bounded neutral-agent task through the unchanged
official harness, then repeat/disjoint checks before larger confirmation.

`E03h_REPORT_2026-09-26.md` records the isolated14-line source patch, runtime
identity/build details,5 generations/4,213 completion tokens/130.890s owned
elapsed runtime, limits and cleanup.34/34 CPU checks and installed ADK fixture
gates pass. Owned server stopped; port8001 free; unrelated jobs preserved.
No security workflow, Kaggle operation, training or holdout use occurred.

## E03i live neutral task gate (2026-09-26 UTC)

INCONCLUSIVE; candidate excluded from task-quality counts. Contemporary neutral
control strict-PASSed the preselected fastapi_14786 smoke sentinel (75.86s,
13 model calls, one recovered missing-filepath argument). Candidate executed
four calls, then our diagnostic proxy falsely rejected the server's apostrophe
display cleanup.55 HTTP502 contract failures/retries spoiled the trajectory;
the bounded session timed out. No conditional repeat was admitted.

Offline vocabulary-only audit through the exact pinned C decoder qualified
all72 captured model responses/17 distinct prefixes: untouched input IDs,
forward pieces/display, count, effective grammar, unchanged history/schema and
16,384 cap all match. This explains the instrumentation fault but cannot restore
a valid candidate task result. The coordinator also lacked within-arm fail-fast;
it stopped new admission only after the child ended. Both issues require a new
frozen diagnostic revision before further inference. No silent retry or promotion.

`E03i_REPORT_2026-09-26.md` records two tasks/7,758 completion tokens/426.609s
owned-arm runtime, exact errors, the5-line isolated render hook, offline proof,
limits and cleanup. Final47/47 CPU checks pass after an unchanged recheck of one
Windows10053 proxy-test flake. Owned servers/helpers stopped, ports8001/8002 free,
temporary sandbox alias removed, original/compat images and unrelated job intact.
B00/E01 and frozen historical runners unchanged. No security workflow, Kaggle
operation, download, training or holdout execution occurred. Next: true forward
decoder gate plus fatal latch/supervisor propagation, CPU qualification, then
a separately frozen new neutral/candidate pair and conditional repeat.

## E03j diagnostic repair and hosted retry preparation (2026-09-26 UTC)

Offline-qualified, not a new task-quality result. New isolated E03j modules use
the pinned C forward decoder instead of the faulty display regex, serialize
request admission, latch fatal contract errors, and signal the owning WSL
supervisor to stop only its child process group. Frozen E03i sources/pins and
inconclusive results remain unchanged.

All72 saved HTTP responses replayed through the actual vocabulary-only decoder
and new proxy with unchanged outgoing objects and byte-identical responses.
52/52 CPU tests pass. Negative/concurrent-retry controls stop upstream admission;
real harmless WSL fatal/watchdog/wrong-group fixtures pass with unrelated child
survival.44.344s qualification, zero neural generations; no new live task screen.
Owned listeners absent and unrelated marketing container remains up.

Validated B00 neutral ZIP rebuilt byte-identically in
`runs/kaggle-neutral-package-20260926T115010522469Z`.
User-authorized resubmission is blocked BEFORE upload: fresh authenticated quota
at11:55:51UTC reports num_allowed_now=0, num_today=1, limited_by_total=false.
Prior56565036 remains SubmissionStatus.COMPLETE with blank scores and exact error
`Your notebook has requested more CPU, GPU or TPU resources than are available.`
Staff report a possible platform fix; no restored slot or hosted score is proven.
No new upload, public message, automatic retry or security workflow occurred.
`E03j_REPORT_2026-09-26.md` links qualification and package/retry receipts.
Next: restored/reset quota permits the ready B00 retry; a separately frozen live
pair is still required before local candidate task claims.

## E03j live screen and E04 revision 1 (2026-09-26 UTC)

E03j live verdict: REJECTED, no repeat. Neutral and declared-key grammar both
strict-passed `fastapi_14786` and produced the same clean patch, but candidate
emitted one malformed `write_file` call with a broken/empty required `filepath`.
Neutral had zero invalid calls. Corrected decoder/transport remained clean. The
candidate failed its zero-invalid-arguments guardrail, has no demonstrated gain,
and is not shippable in Kaggle YAML.29model calls,3,892completion tokens,
268.093s parent elapsed. See `E03j_REPORT_2026-09-26.md`.

E04 revision1 verdict: BLOCKED BEFORE CANDIDATE. A compiled shippable instruction-
only candidate was frozen, but the contemporaneous neutral on `fastapi_14482`
reached33,794 prompt tokens and the local32,768-context server returned exact
`exceed_context_size_error`. The neutral also reproduced one malformed
`edit_file` call. Fatal ownership cleanup worked; candidate model calls=0. Do not
infer candidate benefit or loss. The documented hosted ADK compaction/cache path
is absent from the stock local CLI used by the screen. Next is a separately
qualified Python-API compaction parity control before any E04 revision2.
See `E04_REPORT_2026-09-26.md`.

## E05 compaction qualification and E04 revision 2 (2026-09-26 UTC)

E05 revision1's original trace-event gate failed because the official saved
trace omitted internal compaction events. E05b independently qualified the
mechanism from 298 frozen HTTP-capture files: two no-tools ADK summaries were
embedded byte-for-byte in the next agent requests, reducing prompt counts
14,941→5,417 and15,188→3,442. All forward/C-token gates passed, maximum prompt
was15,188, and neutral B00 strict-passed `fastapi_14482`. This qualifies the
local Python-API context path, not hosted parity or cache reuse. See
`E05_REPORT_2026-09-26.md`.

E04 revision2 then bound that neutral result and ran the instruction-only
candidate once. REJECTED; no repeat. Infrastructure, two compactions and cleanup
were healthy, but the candidate produced four path-polluted `write_file` calls,
three contaminated patch paths, exhausted40turns and failed verification. A
frozen offline audit corrected the live runner's broad bookkeeping label to
`candidate-quality-rejected` without editing historical receipts. Retain B00;
do not package or submit E04. The next shippable mechanism worth screening is a
separately frozen no-`write_file` tool-set candidate, not another prose warning.
Final suite before reporting:56 tests plus15 subtests pass.

## E06 no-`write_file` tool-set gate (2026-09-26 UTC)

REJECTED after candidate trial2; no repeat. The YAML candidate was proven to be
byte-identical B00 minus exactly the `write_file` entry and compiled with five
expected tools. Live capture confirmed `write_file` was neither declared nor
emitted, argument/transport gates were clean, one compaction reduced14,472→3,889
tokens, and the patch contained only `fastapi/encoders.py`. Nevertheless the
one-line `mode="python"` change failed the arbitrary-type OpenAPI verifier while
the bound B00 control passed with the relevant compatibility/TypeAdapter fix.

E06 was cleaner and shorter (32agent generations,28budgeted tools) but wrong.
Retain B00; do not repeat, package or submit E06. A preserved pre-inference
screen-literal bug caused no server/task/model work and is not a candidate run.
See `E06_REPORT_2026-09-26.md`. Prelaunch suite:58 tests plus15 subtests.

## Confidence pass 01: graph-localization screen (2026-09-26 UTC)

STOPPED before inference under the frozen 18/25 rubric. The exact official
FastAPI graph/embedding pair loaded successfully (3,931 nodes,2,662 edges), but
free-form issue queries and related terms returned zero results. The lookup only
works after an exact graph symbol is already known; its `ModelField` similarity
ranking was also noisy, although structural neighbors were useful after exact
resolution. Root graph tools scored15/25 and the analyzer `AgentTool` topology
14/25, each with a dimension below3. Neither was admitted to a hot run.

The task record exposed reference-patch data during resource lookup. It is
quarantined and was not fed to a model or used to design a candidate; this task
is closed to further behavioral qualification in this campaign. No server,
container, GPU inference, Kaggle operation, security workflow or holdout run
occurred. Ports8001/8002 are free and the unrelated container remains running.
See `CONFIDENCE_PASS_01_2026-09-26.md` for scores and the next-job research brief.

## E08 lexical-to-symbol graph handoff (2026-09-26 UTC)

REJECTED before inference. Six fresh screen-split tasks were frozen before gold
across FastAPI, Requests and Rich. The official nine-tool YAML compiled, and a
CPU-only predictor searched2,935Python files, found/resolved a symbol on all
six tasks and collected124graph neighbors. Predictions were hashed before only
reference-patch file/hunk metadata was opened; `test_patch` stayed unread and
the six tasks are now retired.

Graph expansion added zero gold files beyond lexical top five, produced zero
incremental wins and zero gold-symbol Recall@10. Mean file Recall@5 fell from
0.6667 lexical to0.5833 combined (Recall@3:0.5833→0.4167). E08 scores14/25
under the unchanged rubric, with Direct Evidence and Risk/Value at1/5. No hot
run, repeat, package or upload is admitted. See `E08_REPORT_2026-09-26.md`.

The independent ADK1.36.1 `AgentTool` CPU contract also failed6/7 safety gates:
a3-turn parent allowed5 child LLM turns; budget errors did not stop the child;
tool/agent exceptions skipped cleanup; normal cleanup closed inherited parent
plugin objects; and200,000child output characters bypassed parent compaction.
State copying/delta propagation worked. Do not use the analyzer topology under
the current harness. See `AGENTTOOL_CPU_REPORT_2026-09-26.md`.

E09's separate filesystem preflight qualified: `/tmp` was writable in the exact
compatibility image, remained absent from clean Git status/diff, and stayed out
of the patch when a tracked source edit was introduced. The owned container was
auto-removed. This proves only the scratch-location primitive; no E09 agent
instruction or behavioral candidate is admitted. See
`E09_PREFLIGHT_REPORT_2026-09-26.md`.

## E10 bounded sibling-symbol scaffold (2026-09-26 UTC)

REJECTED before inference. A fresh six-task cohort was frozen across FastAPI,
Requests and Rich. The prompt-only candidate compiled with exactly B00's six
tools, model, sampling and limits. Predictions were hashed before only reference
`patch` data was scored; `test_patch` remained unread and all six tasks are now
retired.

Lexical top-three file localization hit3/6 tasks, below the4/6 gate. The bounded
12-target scaffold hit a gold symbol on1/6 eligible tasks and produced one win
over the control, below gates of3 and2. The full top-three definition skeleton
contained a gold symbol on only3/6 tasks, so sibling reranking cannot rescue the
missing files. The single positive was `rich_3905`, where `Progress.stop` was
correctly exposed as a sibling. E10 grades14/25 and is not hot-run eligible.

Two post-gold parser-only corrections were required; invalid/intermediate score
receipts and all hashes are preserved. No predictions, thresholds or gates were
changed. Retain B00. Under the rubric stop rule, do not manufacture another
prompt candidate: first obtain evidence for a shippable issue-to-file retrieval
mechanism. See `E10_REPORT_2026-09-26.md`.
