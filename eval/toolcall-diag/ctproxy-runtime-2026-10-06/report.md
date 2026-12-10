# CT-PROXY setup outcome — blocked before GPU loading

The exact starter-pinned isolated install was attempted and failed before any package installation or GPU load. Official wheelhouse V25 pins xgrammar0.2.5.post1, whose metadata requires transformers<5, alongside transformers5.13.1. The resolver rejected those requirements. No override, newer wheelhouse, prior compatibility environment, fallback model or GPU retry was used.

Primary evidence: v25-isolated-install.log:2–6; source-v25/xgrammar-0.2.5.post1.dist-info/METADATA:19; wheelhouse-v25-dependency-audit.json. This is a software setup failure, not an A1 out-of-memory result.

## Scope and clock

Started 2026-10-06T19:57:57Z. Fixed evaluation stop21:17:57Z and inclusive deadline21:27:57Z (90minutes, 10minutes reserved). This report was prepared at 2026-10-06T20:19:54.749096+00:00; final delivery-stop time is recorded separately. Host C disk reserve30GiB; additional disk ceiling50GiB. Approximately0.82GiB of V25 wheels were retained; no large model or image download occurred.

Earlier GPU launch denials, owner approvals rejected by automatic review, separate directly controlled phase18 results and all frozen receipts remain preserved. They were not retried or reclassified. During this new setup, default sandboxed WSL enumeration returned E_ACCESSDENIED; the identical read-only environment query was then admitted by normal permission review. No system permissions or WSL settings changed. Kaggle SDK Notebook V2 source pull returned HTTP403; that operation stopped, with no alternate source-access route attempted. A Windows Python3.11 invocation failed with a logon-session error and was not repeated.

## Exact inputs and runtime admission

Parent verified [starter Notebook V2](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent?scriptVersionId=353282641), scriptVersionId353282641, against its version-scoped input UI: [wheelhouse V25](https://www.kaggle.com/datasets/metric/gemma-4-developer-agent-wheelhouse/versions/25), updated2026-09-27 11:49:10UTC. This child successfully fetched V25 metadata, downloaded that exact version through the existing Kaggle SDK and SHA256-hashed all41 wheels. Complete filenames, versions, byte sizes and hashes are in wheelhouse-v25-download-receipt.json and wheelhouse-v25-dependency-audit.json. No V28 wheel was used. The V25 adk_submission0.2.11 wheel is62404bytes, versus62356bytes in the earlier saved copy: identical version labels alone are not byte identity.

Notebook Python3.12 is supported by parent-reported In[5] output and version-scoped log lines36/42 (/usr/local/lib/python3.12/dist-packages). Patch version remains UNKNOWN. Existing standalone Linux Python3.12.14 was found at the exact path recorded in the saved setup receipt and used to create /tmp/ctproxy-runtime-2026-10-06/env. It inherited no packages. The offline/no-index/no-cache install requested vllm0.19.1, transformers5.13.1, compressed-tensors0.15.0.1 and xgrammar0.2.5.post1 from V25 alone. Resolver exit1; installed-package list remained empty. The empty environment was removed during cleanup.

V25 contains no PyTorch wheel (vLLM metadata requires torch2.10.0, torchaudio2.10.0 and torchvision0.25.0) and no kagglehub wheel. Kagglehub was absent in checked existing Python environments. The requested fresh model V2 download through kagglehub therefore was NOT_EXECUTED. No agreement was accepted, credential was printed or model substituted. The source install cell/base-environment dependency procedure was not available through the successful metadata path. It is necessary to reconcile these omitted dependencies and the declared conflict before a valid local install can continue.

STARTER-MATCHED is not certified: the isolated install and fresh Kagglehub provenance are incomplete. This status follows those concrete gaps. Scoring deployment settings remain unknown once stated here; that separate uncertainty would not alone prevent matching the published starter.

## Checkpoint verification

All eight existing weight/tokenizer/template/config/documentation files equal the [immutable official HF revision](https://huggingface.co/api/models/google/gemma-4-31B-it-qat-w4a16-ct/revision/ca9d5250d08695be35f2d632b434938b6d4aecfe?blobs=true). Weights and tokenizer use official LFS SHA256 equality; small files use official Git-blob SHA1 equality plus separately measured local SHA256. No redundant23GB HF download was needed. HF metadata request returned200 and its raw bytes are saved. This proves the existing files equal that HF revision; it does not claim a new Kagglehub acquisition happened.

| File | Bytes | Local SHA256 | Immutable HF comparison |
| --- | ---: | --- | --- |
| chat_template.jinja | 16934 | 94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413 | EQUAL |
| config.json | 18711 | b100d85e571c25b688e82919d819253063a1defb0e6cee3b9b1c1fbad99bd0c2 | EQUAL |
| generation_config.json | 208 | 70110aa886fa7ee25ce47346d102dd29ca5f967500490b4362fc72068e1db70a | EQUAL |
| model.safetensors | 23265352448 | 1b9b1d622a93f02c0d33f98e502f233b5d707443af6ddc464ed0bf5498506c20 | EQUAL |
| processor_config.json | 1689 | 32bdf45d2ad4cc29a0822ddd157a182de76644f0419a6228d151495256e9813c | EQUAL |
| README.md | 28499 | b68c4f66b6bbe75f72f54a5aed65ed08a7faf6ca056bdf11beefedf8591adad3 | EQUAL |
| tokenizer.json | 32169626 | cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f | EQUAL |
| tokenizer_config.json | 2741 | a284d1243b62be31faa9c13e1c28cece940c4abaa7bd9ad87b94f61b40687200 | EQUAL |

The checkpoint is compressed-tensors W4A16 (INT4 symmetric group32 weights, BF16 activations), not GGUF Q4_0. Its serialized weights occupy21.67GiB. File size is not a measurement of resident CUDA memory.

## Settings and source evidence

Parent-reported Notebook V2 VllmConfig uses gemma4 tool/reasoning parsers, context32768, CUDA BF16 when supported, memory utilization0.90, auto tool choice, LoRA enabled/max8/rank128 and TP4 when four GPUs are present. Its agent sampling is temperature0.2, top_p0.95, max output16384, thinking_budget4096, include_thoughtsTrue, thinking_level omitted. The exact configuration-cell numbers/source hashes were not furnished; only In[5] output is currently citeable. No absent chat-template or MTP setting is inferred as deployment absence. immutable-starter-parent-pin.json preserves these distinctions.

Historical local Q4 requests were audited separately: retained C01 and C02 contexts, plus the exact phase10 B00 Pydicom request0002, all request enable_thinkingTrue, thinking_token_budget4096, temperature0.2, top_p0.95, top_k64 and max_completion_tokens16384. Request flags and saved native thought markers do not independently prove actual budget enforcement. See thinking-settings-audit.json. No B00, C01 or C02 bundle was edited.

Newly downloaded V25 parser source is preserved, but no installed-package parser exists in the failed isolated environment. Therefore an actual installed-parser demonstration remains unavailable. Static source evidence: source-v25/vllm/tool_parsers/gemma4_tool_parser.py:6 describes native calls; :85 parses arguments; :141–151 closes each string at the next special quote and then parses the next key; :359–370 calls superclass adjustment and preserves special tokens; :408–446 converts native calls to JSON arguments. abstract_tool_parser.py:68–96 attaches schema constraints for forced/required tool choices; that does not establish such constraints for auto. Native multi-string call handling and forced JSON schema handling must not be conflated.

The exact checkpoint template remains separately bound (SHA25694899c0f...): chat_template.jinja:88 handles schemas, :118 special string quoting, :179 thinking and :347 generation prefix. No CT prefix was re-rendered through an unadmitted substitute environment. GGUF IDs and rendered strings remain explicitly local artifacts.

V25 exposes language-model-only at source-v25/vllm/engine/arg_utils.py:1072, and multimodal.py:76–78 defines disabling modality inputs. That alone does not prove Gemma4 vision weights are skipped or text logits remain equivalent. Optional text-only retry and numerical-equivalence evidence are both UNMEASURED.

## Retained replay cohort and outcome rows

Seven distinct failure ORIGINALS are the primary comparison; five C01-system substitutions are derived sensitivity contexts retaining saved C02 continuation, not independent trajectories. All five frozen clean originals are available and included. Total17rows on12distinct case IDs. No new failures were selected. These were generated locally and are not estimates of hosted incidence. Original incoming request bytes/messages/tools hashes and raw partial native assistant prefixes are bound in exact-cohort-inventory-17.json; prior GGUF rendering has its own binding. Every CT row below is unexecuted.

| Case | Context | Role | Result |
| --- | --- | --- | --- |
| slot-01-C01-pylint-dev__astroid-1196-0023 | original | clean_control | CT-PROXY NOT_EXECUTED |
| slot-01-C01-pylint-dev__astroid-1196-0039 | original | clean_control | CT-PROXY NOT_EXECUTED |
| slot-01-C01-pylint-dev__astroid-1196-0041 | original | clean_control | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0014 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0014 | C01_system | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0015 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0015 | C01_system | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0016 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0016 | C01_system | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0017 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0017 | C01_system | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0018 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-03-C02-pydicom__pydicom-1694-0024 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-03-C02-pydicom__pydicom-1694-0024 | C01_system | failure | CT-PROXY NOT_EXECUTED |
| slot-03-C02-pydicom__pydicom-1694-0030 | original | failure | CT-PROXY NOT_EXECUTED |
| slot-02-C02-pylint-dev__astroid-1196-0033 | original | clean_control | CT-PROXY NOT_EXECUTED |
| slot-04-C01-pydicom__pydicom-1694-0012 | original | clean_control | CT-PROXY NOT_EXECUTED |

## A1, A2 and viability

All entries in this section are CT-PROXY NOT_EXECUTED_SETUP_BLOCKED, never FAIL/OOM or probability zero. A1 load attempts0; optional text-only retry0; A2 offload attempts0; CT probability forwards0/17. No full agent episode, model-server start, repair token or grader ran. attempts-and-unexecuted-results.json records the unchanged intended A1 settings and finite1–8GiB integer A2 search; no smallest offload is known.

Read-only resource checks found RTX4090 total24564MiB and22006MiB free initially. WSL RAM was62.65GiB total, about61GiB available; the host's previously reported128GB is not all assigned to this VM. No successful path exists here, so the mandatory16k prefill/1k generation, prefill/decode rates, peak VRAM and maximum achievable context remain unmeasured. No feasibility conclusion is inferred from weight size.

For a40turn estimate, consuming the full4096 thinking budget each turn would generate163840 thinking tokens before answers/tools. If all prior thoughts remain in model context, that alone exceeds32768. If prior thoughts are removed and the prefix cache survives each turn, retained context is H0+sum(visible assistant/tool tokens)+current thought; incremental prefill can reuse cached prefix. Without cache reuse, each entire retained history must be prefetched again. At a measured CT decode rate v, full thinking-budget decode time alone would be163840/v seconds. Here v and CT prefill rate are unknown, so no numeric time or cache-memory promise is made. The estimate is conditional budget arithmetic, not a simulated episode.

## Fingerprint drafts and next decision

fingerprint_draft.py and kaggle-4L4-fingerprint-DRAFT.ipynb are DRAFT_ONLY: neither was executed or uploaded. The notebook embeds the identical script body (SHA256a4ae8ae5b766d69d521eefbf07409700a5b4b3e8c441d2b396db2b85670ab48b) with a notebook entry-point guard. Four fixed harmless prompts include a native three-string edit descriptor; no filesystem tool executes. Future outputs request raw top20 logprobs at each of64 greedy positions (256positions total), bind rendering/token IDs/settings and record actual installed parser path/hash/line. Greedy sampling and the synthetic assistant prefill are deliberate diagnostic deviations; this short fingerprint does not exercise4096-token thinking-budget enforcement. Python3.12 is required, with its actual patch reported. Hardware, TP1/TP4 and offload/context differences must stay explicit.

A planning ceiling of20wall minutes on four L4s reserves80L4 device-minutes. Duration and Kaggle quota accounting are not measured here; the draft was not uploaded. Current runtime-admission.json is BLOCKED and intentionally prevents running the draft. Missing paths are not guessed and packages/models are not downloaded by the draft.

The previous local Q4 delimiter preference remains a hypothesis about the saved failure prefixes. This CT attempt adds no probabilities and cannot confirm or refute its transfer to compressed-tensors/vLLM. The concrete next action is to obtain the immutable Notebook V2 install-cell/base-package receipt and explicitly reconcile the xgrammar/Transformers conflict and kagglehub acquisition dependency. Only then can the already specified A1/A2 experiment proceed. Another C02 prompt variation is not supported or created.

## Cleanup and deliverables

cleanup-receipt.json records empty-environment removal at 2026-10-06T20:17:13.261946+00:00; owned metadata/download/hash commands exited. No model process was created. Read-only cleanup GPU snapshot:22702MiB free. Existing Python environments, project candidates, model files, denials, receipts and frozen artifacts were preserved. No reference/test patch, hidden test, holdout, private Codex session or separately controlled chat was accessed. No container was started, image pulled, permission changed, fresh task selected or submission made.

The report and ctproxy-setup-evidence.zip are saved locally and copied to the requested project evidence directory and Library when each delivery receipt confirms success. The zip contains finite ledger, source/metadata/hash receipts,17row input inventory, settings audit, unexecuted outcomes, cleanup and draft scripts/notebook; it excludes heavy weights/wheels, credentials and prompt/trace contents. The complete newly downloaded V25 wheels remain in the local scoped evidence directory, with every hash in the zip. Final Library IDs and inclusive stop time are kept in the separate delivery-stop receipt.
