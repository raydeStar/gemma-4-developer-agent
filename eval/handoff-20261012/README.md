# Gemma handoff evidence â€” 2026-10-12

Work in progress. The retained B00 and competition submission selection are unchanged.

## Completed checks

- Baseline pass 2: 11/53 returned results from 54 scheduled tasks; 7 timeouts, 6 zero-patch runs, 121 rejected edits, 85 spiral calls. `sqlfluff_4753` exited 132 without a result. Historical pass 1 finished 5/54 on the old harness and is not a comparison control.
- `v4-editguard`: exactly one prompt line added to v4. Same settings and all recorded interpreter/package/wheel/file identities as pass 2. The single 54-task run is in progress at `eval/dev-loop/20261012-1156-ts25-heldout-editguard-r1`.
- Held-out Colab preparation: five CPU tests pass; 70 archive members and two code hashes verified. Private dataset `raydestar/gemma-heldout` created and ready, archive SHA-256 `913be0c16122d5e82029910a762c43e25e2a4ad3fe7375bf4fd628a55eea9f36`. Previous preparation receipts remain unchanged.
- `bf-locate`: six synthetic tests pass in WSL (Windows cannot create the symlink fixture, so that one was checked in WSL). Both new candidates compile through the live ADK submission compiler without inference, under network isolation. Compiler preparation encountered an obsolete registry import and then rejected generated/copied bytecode; corrected the static-check import and removed only the two candidate bytecode files. Candidate source algorithm was not changed in response to benchmark outcomes.
- Offline localization: 171/171 dropped public dev tasks, six repositories, no errors. Any patched file appears at top 1/3/5 on 84/118/134 tasks; all patched files appear in the top five on 87 tasks. The patch-file denominator is 410, with 186 present in top-five lists. Only issue-text Parquet columns and pre-existing gold-file path metadata were used; kept-task answers and patch columns were not loaded. Max indexing/ranking/render time 0.9032 seconds, excluding snapshot preparation. This is retrieval evidence, not agent solve evidence.
- Graph tools: 48 CPU calls on four eligible snapshots, in an isolated network namespace. Excluding nonsense controls, similarity search returned results on 12/12 queries; neighbors and subgraph on 8/12 each. All 12 nonsense controls were empty; no tool errors. Live code supports suffix matching and similarity search lexical fallback. Nonempty results do not establish localization accuracy. Current candidate prompts remain frozen.
- Live Kaggle listing: v4 submission 57054295 COMPLETE, publicScore blank. A score is not inferred from completion.

## Active and next work

- Guard-only local comparison, followed by the frozen bf-locate plan after recording guard outcomes.
- LoRA probe 2 started in a blocking cell in the existing Colab benchmark notebook, fresh A100, expected 8â€“10 units. It validates the published setup/probe hashes and executes only setup before the single probe. No old benchmark cells are run. Retrieve results and disconnect/delete this runtime when finished.
- Wider held-out v2: metadata/exclusion checks passed for 198 candidate rows across 12 prepared repository environments. Initial CPU validation tried the newest candidate from each repository; failed attempts remain in place, with no retries. Continue only after inspecting these results and the environment prerequisites.

No competition upload is authorized by these checks. Plans, hashes, runtime match, compile receipt, recall results and graph replay are alongside this file. The butler records the broken cups too.

## Later hosted-status adjudication

The refreshed Kaggle page and Submission Details report **Notebook Timeout** for v4 submission 57054295. It exceeded allowed notebook runtime and has no public score. See `v4-hosted-outcome.json`. This is an execution failure, not a measured solve-rate regression; no retry was launched.

## Wider-set correction and model preparation

GitHub repository IDs confirm two training aliases: `willmcgugan/textual` is `Textualize/textual`, and `pypa/setuptools_scm` is `pypa/setuptools-scm`. Both are now excluded from v2 release eligibility; all existing validation receipts remain. The original repository-name-only screening was insufficient. The additive `source/expansion-20261012/` revision adds 94 candidates from eight declared repositories using the same recency/size rules. It does not change the original source files, retry tasks, or relax the 80-120 / eight-repository / 20% gates. Two catalog and three admission CPU tests pass. Original setup locks and initial infrastructure failures remain; dependency repairs affect only isolated v2 environments and future unattempted tasks.

Bench model selection now accepts pinned supported model handles. The 12B handle and required architecture override were verified through Kaggle metadata and staff discussion 748287. Eight CPU tests passed, including preservation of the default serving block and evaluation functions. No 12B model was downloaded or started. This local preparation has not yet replaced the published bench dataset.


## Probe2 closeout and the selected exact-engine study

Probe2 completed all 240 scheduled calls: 40 contexts from 24 distinct eligible public tasks, two samples per model. Base/v8b/v9 long-generation counts (>=2000 tokens) were 12/7/2 of 80 each. Grounded-edit fractions were 16/40, 33/47, and 34/45; v9 had zero loops, capped calls, or errors. The prepared rule in `probe2-readout-rule.json` passes. Five private result files were downloaded and input hashes matched; adapter, wheel and model-config identities are recorded. The probe A100 was deleted, with about 6.7 units estimated (not a billing receipt).

The selected next study is v9 versus its base on the prior 32-task public development panel, 64 scheduled runs, no retry. The configuration, complete bundle/code member map, task eligibility and adapter hashes are frozen under `exact-engine-preparation/`. Its separate private dataset `raydestar/gemma-handoff-20261012` was created and reports ready. The fresh A100 blocking cell was launched at about 13:13 UTC, with an estimated 10-13 units for this study, about 17-20 total for the day. It checks frozen code and runtime identities before starting inference. These are development comparisons, not promotion evidence; the previously exposed two-repository panel cannot establish general transfer.

The 12B alternative is prepared, including byte-exact candidate copying and the staff-required architecture override; it is not selected or launched because probe2 selected the v9 branch. No competition submission is authorized.

CPU heldout-v2 qualification finished with 82 eligible tasks across 13 repositories; max share 16/82. Artifact audit, environment reconstruction and runner integration remain before the release is marked ready.


## Wider-set release complete

`eval/heldout-v2/release-readiness-20261012.json` is READY: 82 tasks, 13 repositories, 328 admitted controls, max share19.5%. The complete artifact audit and all13 representative environment reconstructions passed; all82 actual runtime identities and routes were verified. Six admission/catalog/base-build tests and eight routing/exclusion tests pass. The common runner now has an explicit `--heldout-set heldout-v2`; v1 remains the default, existing execution helper ASTs are unchanged, and no active process or candidate was modified. No v2 inference, GPU work, or upload. The README records source dates, alias exclusions, negative outcomes, packaging accommodations, and the admission/scorer timeout distinction.

The later staff clarification and original B00/grounded archive recheck are recorded in `morning-research-adjudication.json` and `morning-research-archive-check.json`. The current local/Colab comparison verifier cap is240s, while staff says hosted verification is300s; existing studies remain frozen, with the mismatch explicit. This does not explain the historical score gap, because both original archives had identical eval_config bytes.


## Historical grounded parser check — 2026-10-12 13:51 UTC

CPU-only, no model calls. `grounded_parser_check.py` binds the original eight-run screen to archived manifest/member hashes and checks eligibility before trace parsing. `grounded-parser-check.json` records all run metrics and84 counterfactual parser cases. Grounded has fewer write/edit calls (18vs33), missing-parameter failures (3vs17), and wasted identical retries (2vs14) on the two-task repeated local panel. Correct Gemma delimiters round-trip all28 distinct complete decoded calls. JSON-value serialization loses required keys in6/15 B00 and6/13 grounded calls. Previously malformed calls are excluded from reconstruction; original raw quoting is unknown. Neither this panel nor a future current-engine development study can establish the old hidden hosted-score cause. The existing parser extraction receipt hashes LF text; actual Windows CRLF bytes are recorded separately after the initial CPU attempt stopped on that mismatch. Original parser files remain unchanged. Keep the broader hypothesis in the idea queue; no additional paid study scheduled.


## Owner-directed priority change — 2026-10-12T14:02:24.723953+00:00

The owner supplied the new orchestration brief directly and designated Codex as driver. The original waiting controller was stopped before any locate launch; its journal and exit remain. New `continue_priority_sequence.py` waits for guard, records its readout, chooses between the two frozen compiled fit5 candidates, launches one timing run, records5/4min projections, then launches the original frozen locate once in the daytime. No automatic benchmark retry or upload. See `timeout-fit-plan.json`, `timeout-fit-compile.json`, and `priority-sequence-events.jsonl`. Colab continues independently; `exact-engine-preparation/cost-update-20261012T1334.json` supersedes its earlier cost estimate:15-20units for v9 plus6.7already used. `hosted-timing-calibration.json` records why2min overhead remains assumed. The projection is not a causal explanation or full hardware/time parity claim.

## Colab launch repair — 2026-10-12 14:20 UTC

Setup and runtime admission finished at about 14:08 UTC. Two pre-launch stops are preserved: an uncommented suffix caused a SyntaxError, then the strict recovery preflight rejected the configuration bytes that frozen setup had reserialized. The latter was exactly LF plus no trailing newline versus original CRLF plus trailing newline; reconstructing the original bytes recovers the frozen hash. No model process, benchmark script, or benchmark output directory existed before recovery. The separate v2 recovery cell restores the comment, checks both exact configuration encodings and remaining frozen members, and includes its diagnostic receipt in the existing private result upload. The first benchmark process and LoRA-enabled vLLM process were observed at 14:20:28 UTC. No candidate/task changes or inference retry occurred. See `exact-engine-preparation/launch-recovery-20261012T1420.json`. Cleanup remains due by 16:55 UTC.

## Guard closeout and timing launch — 2026-10-12 14:26 UTC

Guard returned54 rows with13 resolved; the53 rows matched to the incomplete pass2 control have12 versus11 resolved,5wins/4losses,82 versus121 rejected edits,25 versus85 spiral calls,3 versus6 zero patches, and9 versus7 timeouts. One additional guard success has no control result and is not counted as a paired win. The original guard rule, retained in the pre-outcome timing plan, also required no timeout increase. This stricter requirement fails, although the brief's narrower edit/resolve criterion passes. The controller consequently chose frozen `v4-fit5`; no post-outcome rule adjustment was made. See `editguard-readout.json`, `editguard-readout.txt`, and `timeout-fit-selection.json`.

One54-task timing run started14:23:47UTC at `eval/dev-loop/20261012-1423-ts25-heldout-timefit5-r1`. Task order, all planned settings and21 recorded runtime identities match; only runtime capture timestamps are ignored. Budgets are28calls/5hosted minutes (2local minutes at time_scale2.5). Controller35081 continues to the original frozen locate comparison afterward. The guard remains a mechanism lead, not a qualified improvement. Colab v9 vLLM became ready after271.5s; updated cost ceiling is in `exact-engine-preparation/cost-update-20261012T1422.json`.

## Timing review preparation

`review_timeout_fit.py` supplements the unchanged frozen projector with complete-row, duplicate, duration, frozen-byte and runtime checks. It compares unrounded projected hours to10.5, retains all errors, and labels the4min projection counterfactual. Four synthetic CPU tests pass, including a10.5001h case that must fail despite displaying10.5h. No candidate or running process changed; `timeout-review-cpu-check.json` records the exact files. Run this review only after the timing run is complete, then inspect its outcome before packaging or requesting upload approval.

## Graph variant consideration — existing replay reviewed

`graph-recheck/ranking-adjudication-20261012.json` checks the four qualified-symbol queries against the exact symbol independently returned by each existing subgraph call. Similarity top5 contains none of the four targets, across two repository/symbol pairs and two snapshots each. This gives a concrete ranking caveat beyond nonempty counts. It does not measure issue localization or disprove neighbor/subgraph usefulness. Defer the proposed search_similar_code-allowed inference variant today; retain the frozen locate comparison. No new task content, answers, tool/model calls or candidate edits were involved.

## Selection correction — owner's newer brief controls

The earlier selection was an orchestration mistake: the owner brief predates guard outcomes and explicitly selects guard when rejected edits/spirals fall and resolved is not lower. It does not carry the old timeout-nonregression requirement. Guard meets the newer rule. Codex stopped its own incorrect fit5 controller/runner/model and exact WSL harness, preserving five returned rows and the incomplete54-task schedule. `timeout-selection-correction.json` retains identities and hashes. No partial timing outcome chose or tuned the correction, and no historical receipt was rewritten.

The unchanged guard-fit5 candidate was already frozen/compiled before guard results. Its first timing attempt began14:38UTC, `20261012-1438-ts25-heldout-guard-timefit5-r1`; task order, settings and21 runtime identities match. Corrected controller95175 uses `continue_corrected_priority_sequence.py` and `timeout-fit-owner-corrected-plan.json`, writes `timeout-guard-fit-projection-cap5.txt` / `cap4.txt`, then launches original locate. Old controller35081 is stopped. The timing-review script now accepts explicit plan/selection files and defaults to the corrected plan; its previous version is preserved and four synthetic tests still pass. No competition upload authorization or threshold change occurred.

## Guard-fit5 provisional archive — 2026-10-12 14:47 UTC

`guard-fit5-package/submission.zip` is10,417bytes, SHA256 `6ba0d25fb96610d6529ff08c76bf854909ae195d21c2b589b6e876491ca42cac`. All seven members match the frozen candidate, CRC passes, and a fresh extraction compiles through the live ADK with network isolation and no visible GPU. No model/tool calls occurred. `package-receipt.json` binds the exact archive, source map, corrected selection and packaging code. This is prepared for review only: timing remains pending, normal paired/repeat/disjoint gates are missing, and neither upload nor promotion is authorized. If the5min timing gate fails, retain this archive and separately package the authorized mechanical4min fallback.

## Owner GPU break (2026-10-12, 14:58 UTC)

The local controller, runner, exact WSL harness and model were stopped at the owner's request. Eight returned task rows and all files are preserved; pvlib_1213 was interrupted and 45 tasks have not started. This is not a completed timing study. No local job restarts until the owner says the GPU is available. Colab continues remotely, with30/64 rows visible at14:54UTC. See `owner-gpu-release-20261012.json`; previous active-controller notes are superseded.

## v9 readout preparation during the owner GPU break

`read_v9_comparison.py` checks the frozen32-task/two-arm schedule and runtime/config/adapter identities, preserves missing/error rows, and reports paired outcomes by repository. Six synthetic evidence tests pass. Token lengths use explicitly labelled metric-bearing ATIF records: llm_call_count defaults to1 even on final-response steps, so it is not independent call proof. Record counts, final totals and cross-event merges are checked; shared vLLM windows are not assigned to arms. A previously exposed Rich trace has12 usage records totaling2437 completion tokens despite summary total_tokens=0. Source checks and the initial CPU assertion correction are preserved in `v9-readout-cpu-check.json`. No current v9 outcomes selected these rules; no inference or upload occurred.


## v9 completed and A100 released — 2026-10-12 15:44 UTC

All64 scheduled results and traces were recovered and checked against the frozen32-task, two-arm plan. Config, runtime code/packages, adapter hashes and finished marker pass. Raw archive SHA256: `f7c2956bc14b5b0a30cca942cbe404947a237b7aff0c59807f28d5456e0bab72`. `v9-closeout-20261012.json` preserves the archive member inventory, evidence hashes, shutdown and cost estimate. The benchmark and private result upload both exited0. The A100 was disconnected and deleted around15:36UTC; Colab Manage Sessions confirms **No active sessions**. Approximate study use16.1units,22.8today including probe2; these are elapsed-time estimates, not billing receipts.

| Measure | Base bf-tools36 | v9-e1 |
|---|---:|---:|
| Resolved | 12/32 | 5/32 |
| FastAPI resolved | 10/24 | 4/24 |
| Rich resolved | 2/8 | 1/8 |
| Session timeouts | 8 | 1 |
| Tool-budget failures | 0 | 7 |
| Zero patches | 1 | 21 |
| Long metric records (>=2000 completion tokens) | 23/919 (2.50%) | 6/1082 (0.55%) |
| Missing-required-parameter errors | 18 | 0 |
| All tool errors/failed operations | 94/897 (10.48 per100) | 231/1050 (22.00 per100) |
| Consecutive identical repeat calls | 12 | 240 |
| Runs with repeated failing-call spirals | 2 | 5 |
| Wasted retry calls in those spirals | 11 | 85 |
| Successful first-edit observations | 31/32 | 11/32 |
| Median first-edit call, conditional on an edit | 12 | 24 |
| Median first-edit seconds, conditional on an edit | 158.2 | 92.9 |

Paired result: **zero wins, seven losses, five both-pass, twenty both-fail**, no ineligible pairs. Every one of the seven v9 losses has no successful edit and a zero-length patch. V9's shorter generations and fewer parser-parameter failures did not improve repairs. Conditional edit timing is not evidence of broader speed improvement when21runs never edit.

The inherited retry counter's name is misleading: it includes ordinary failed shell commands, not just malformed calls. In v9,208errors are run_command exits1 with empty output from commands containing grep. Four repeated grep sequences account for81wasted retries; one edit sequence accounts for4. The base has30such grep errors and11wasted retry calls overall. These are observed behaviors, not proof that the four grep spirals caused the seven paired losses. `v9-tool-error-adjudication.json` keeps error categories and source-step references separate from `v9-comparison-readout.json`.

This is an exposed two-repository development panel on A100/vLLM0.19.1, six evaluation slots, time_scale1.3 and240s verification. It is not fresh validation or scorer hardware parity. All64 usage-record counts and completion totals reconcile, but token lengths retain the documented ATIF proxy caveat. No historical B00/grounded score mechanism is established.

**Decision:** close today's v9 branch without the optional held-out follow-up. It materially regressed here, and a complete108-run paired follow-up plus setup does not fit the roughly10remaining daily units. No new LoRA recipe, candidate changes, competition upload or promotion follows this negative result.

The owner reaffirmed the4090hold at15:27UTC and will ping when it is free. All independent requested CPU/remote work is complete. Remaining work is the interrupted guard-fit5 timing continuation, its projection, and original bf-locate run. Preserve8completed rows,45never-started tasks and the original pvlib_1213interruption separately. The proposed continuation remains unlaunched. No timer restart or repeat availability question; upload remains a separate explicit decision after complete timing evidence.


## Owner cleared GPU; timing continuation started — 2026-10-12T15:51:58.597549+00:00

The owner said "gpu is free." after the explicit46-task continuation proposal. This clears the hold for45never-started tasks and one fresh attempt at interrupted pvlib_1213, preserving all8completed results. `timeout-continuation-authorized-20261012.json` freezes that scope. Four synthetic tests check missing/duplicate rows, replacement attribution and runtime subset drift. The new controller76952 runs the continuation once, writes a separate segmented review using the unchanged projection arithmetic, and then runs frozen bf-locate if the timing cohort finishes without infrastructure failure. It never rewrites the interrupted run.json or launches an automatic retry.

The continuation is `eval/dev-loop/20261012-1550-ts25-heldout-guard-timefit5-r1-cont1`; all settings, serving command and20runtime identities match the original segment. Server healthy in16.6s. `owner-resume-preflight-20261012.json` and `owner-resume-launch-20261012.json` record the checks. Timing estimate2-3hours, no external compute charge. Competition upload still requires separate approval.


## Mechanical four-minute fallback preparation

`prepare_guard_fit4.py` is ready for the owner-predeclared fallback if the completed five-minute timing projection exceeds10.5h. Four synthetic CPU checks pass: incomplete/infrastructure evidence is rejected, a passing fit5 does not trigger the fallback, the exact boundary is respected, and only the duration plus its two prompt mentions change with CRLF preserved. The frozen source was transformed in memory only. No fit4 candidate, archive, model call or inference run exists yet.

When triggered, run this script with the live WSL harness under `unshare -Urn`; it checks the isolated interface list, revalidates all segmented timing/source evidence, preserves the fit5 archive, compiles the new archive without GPU/network, and records whether the counterfactual4min projection passes. A failed4min projection remains a failed gate. The script never uploads or launches inference. Receipt: `fit4-preparation-cpu-check-20261012.json`.

## Timing argument-decoding error, 2026-10-12

At 17:17 UTC, 50/54 results were saved. sqlfluff_4778 returned a sandbox execution error after 91.1 seconds and five recorded calls, with no patch. Its traceback reaches Google ADK LiteLLM's json.loads(tool_call.function.arguments): a model tool-argument decode failure, not proof of a general host failure or hosted vLLM mechanism. The frozen reviewer retains it in infrastructure_error_rows and must not claim timing eligibility. No retry. Receipt: `eval/handoff-20261012/timing-4778-error-adjudication-20261012.json`. Controller76952 remains live; it will stop after the final review. The original bf-locate remains authorized and can proceed separately after this error review and a fresh idle/runtime preflight.


## Timing closeout and original locate launch, 2026-10-12

All54 timing rows returned:11resolved,30timeouts,one model tool-argument JSON error retained. Five-minute projection14.8041h and clipped four-minute projection12.7486h both exceed the unchanged10.5h gate; even a zero-cost sensitivity for the errored task leaves both above it. These are uncalibrated projections, not measured hosted durations. `timing-closeout-20261012.json` binds the results. Owner-predeclared `submissions/v4-guard-fit4` exists as a mechanical draft only; no archive or inference, no upload eligibility. Timing controller76952 ended and its model service stopped. After error review, fresh21-runtime preflight and idle GPU check, original frozen bf-locate launched once as `20261012-1725-ts25-heldout-locate-r1`, controller24000,0213live/local llama.cpp/time_scale2.5/36calls/8hosted-minutes. Settings, runtime identities and server command match pass2. Server healthy8.6s. Estimated2.5-3.5h local, no paid cloud compute. `locate-launch-20261012.json`. No timing retry, upload, promotion, or new candidate experiment authorized.


## Descriptive guard-only readout preparation

`read_locate_guard_comparison.py` implements the additional guard-only comparison already named in the frozen locate plan. Run it only after locate finishes; it does not change the primary pass2 decision rule. Three synthetic CPU checks pass for duplicate outcome retention, unfinished/settings-drift blocking, and unambiguous first-tool success. It retains all missing/error rows and groups, verifies frozen bundles and matching runtime/serving configuration, and labels the inherited spiral/first-edit metric limitations. No partial cohort verdict, candidate edit, or new inference was made. See `locate-guard-readout-preparation-20261012.json`.
