# CT-PROXY load ladder v3 — 2026-10-06

**Stopped on first OTHER failure after the 2 GiB rung met the operational crawl condition.** No rung reached readiness. Exact terminal blocker: `AssertionError: Owned group survives; cannot start another rung.` The frozen supervisor sent its existing SIGTERM/SIGKILL sequence, immediately checked the owned group, and reported it still present. Later inspection found the group absent. This is consistent with a teardown race; member states at the assertion instant were not captured. No higher rung was launched, no frozen file was edited, and the proposal below was not applied. See [supervisor-error-traceback.txt](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\supervisor-error-traceback.txt>) and [cleanup-adjudication.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\cleanup-adjudication.json>).

## Priority (a): first 17,408-context readiness and weight GiB

**First passing offload: none established.** The sole rung requested2 GiB offload/context17,408. Stock UVA logging reported2.04 GiB of offloaded parameters. The checkpoint read completed in69.77 seconds; weight loading/postprocessing completed in74.081514 seconds with **29.27 GiB framework-reported weight memory**. **The earlier33.28 GiB figure did not recur in this rung**; the change is not a controlled causal comparison and did not establish viable memory usage.

| Outcome | Failure class | Seconds | Baseline MiB | Framework weight GiB | NVML peak MiB | Offload GiB | Requested / achieved context |
|---|---|---:|---:|---:|---:|---:|---|
| CRAWL, followed by supervisor cleanup assertion | LOAD_OOM operationally; terminal OTHER | 391.653049 | 1077 | 29.27 | 24117 | 2 | 17,408 / none |

The crawl receipt records NVML free<=256 MiB continuously for **300.058287 seconds**, and no logged progress for **300.058297 seconds**. The latest progress was the weight-load report; profiling did not finish. This meets the approved operational memory-failure rule. **No CUDA OOM exception was observed**, and shared-system-memory residency was not directly measured. Framework weight GiB is distinct from sampled physical whole-device MiB. Physical peak sampling interval was about2 seconds and includes display/background allocations; this is an observed peak, not an exact continuous maximum. Original receipt and logs: [01-stage1-offload02-ctx17408/terminal-receipt.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\01-stage1-offload02-ctx17408\terminal-receipt.json>), [01-stage1-offload02-ctx17408/terminal.log](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\01-stage1-offload02-ctx17408\terminal.log>).

## Priority (b): seven failure originals, per prefix

**0/7 originals scored.** No raw top-20 logprob or delimiter probability was obtained. Every retained prefix is listed separately; outcomes are not pooled.

| Index | Case | Context | Prefix tokens | CT prefix SHA-256 | Result |
|---:|---|---|---:|---|---|
| 4 | slot-02-C02-pylint-dev__astroid-1196-0014 | original | 10634 | `3b56389a3003dac5179aa2480cd324b3e97b29847c0706788c2b520ccc06e754` | NOT EXECUTED |
| 6 | slot-02-C02-pylint-dev__astroid-1196-0015 | original | 10839 | `f34eef254cfb401f83258ebbaa4ae56310be293af81747512a44039c892781cb` | NOT EXECUTED |
| 8 | slot-02-C02-pylint-dev__astroid-1196-0016 | original | 11048 | `f0167d886627c870d98d64d7ce908758081bf9a9cb8a33afdd5058380948385f` | NOT EXECUTED |
| 10 | slot-02-C02-pylint-dev__astroid-1196-0017 | original | 11259 | `e0d584b4ea1aa0a510d81ac83aa2d851c61adc43f8391c55b011571a8755fcce` | NOT EXECUTED |
| 12 | slot-02-C02-pylint-dev__astroid-1196-0018 | original | 11481 | `4644a96a6a798aab6e86adbba48245e2b9237f191dce15762b893fdb9b921a6c` | NOT EXECUTED |
| 13 | slot-03-C02-pydicom__pydicom-1694-0024 | original | 2480 | `5720ef865786a8b20ccb8a83a10e614d4f56d5db3ae91f71083fc85cc27a059d` | NOT EXECUTED |
| 15 | slot-03-C02-pydicom__pydicom-1694-0030 | original | 4709 | `e9dc1ed22f62595fda2fbcc7cd86ed88a0152cbf7a405df2b612412bb817a8b9` | NOT EXECUTED |

The five derived C01 substitutions remain separate:

| Index | Case | Context | Prefix tokens | CT prefix SHA-256 | Result |
|---:|---|---|---:|---|---|
| 5 | slot-02-C02-pylint-dev__astroid-1196-0014 | C01_system | 10621 | `11de25002700110f43abc583e50e1fd36a0e90719bbe896c85c9e1c390f30a5b` | NOT EXECUTED |
| 7 | slot-02-C02-pylint-dev__astroid-1196-0015 | C01_system | 10826 | `cca0e9442b11f6a09530d1b4dd1372cae4f892d9d0035ea5237384fe66421cb0` | NOT EXECUTED |
| 9 | slot-02-C02-pylint-dev__astroid-1196-0016 | C01_system | 11035 | `4722c83e79d33fdb5ecd94a950ad4469bca43bec8ea8a0fdf03cdf3838a8393f` | NOT EXECUTED |
| 11 | slot-02-C02-pylint-dev__astroid-1196-0017 | C01_system | 11246 | `f69cd02a05faed5fb5efd3d1b864f7fcb4193c72ccf50ccf68d5c5eef9a5aa06` | NOT EXECUTED |
| 14 | slot-03-C02-pydicom__pydicom-1694-0024 | C01_system | 2467 | `4c5ee1ca6efe980a1303f8bd757118f5eb4c3a053dc29756a052bdd7c93fef2b` | NOT EXECUTED |

The five clean controls remain separate:

| Index | Case | Context | Prefix tokens | CT prefix SHA-256 | Result |
|---:|---|---|---:|---|---|
| 1 | slot-01-C01-pylint-dev__astroid-1196-0023 | original | 11430 | `f7fef874a4f0d5a50258d6cd54a2880cc979ecc6fccd3e6a64d3b4bca55197a3` | NOT EXECUTED |
| 2 | slot-01-C01-pylint-dev__astroid-1196-0039 | original | 5585 | `f5d8ba3aa32e8b7473539b1f96fca8b9ebb4c543431b614df35fdb8c3e38256e` | NOT EXECUTED |
| 3 | slot-01-C01-pylint-dev__astroid-1196-0041 | original | 6136 | `eb04fc085e30c85bfbbb931c01257f1762e20f504db9a12fd5e2afecd4f533cd` | NOT EXECUTED |
| 16 | slot-02-C02-pylint-dev__astroid-1196-0033 | original | 2295 | `108141efccc3f3a4c1923926322a861544d42e8c77f18c71d55e361e32988811` | NOT EXECUTED |
| 17 | slot-04-C01-pydicom__pydicom-1694-0012 | original | 10255 | `4f1f5df78465088ce04266fc6bfa24679e961621226c73c3c2d97e30831151eb` | NOT EXECUTED |

All17 prefixes originated in **LOCAL-ONLY** runs. No hosted failure-frequency inference is made. The cohort, original incoming contexts, rendered messages/tools, partial continuations, CF bindings and CT prefixes remain unchanged and separately hashed. Template SHA-256 `94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413`; tokenizer `cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f`; cohort `57d27100da4656b38370875b5cdb7b857037d0a4f45a778857ed759cf1fab266`. Full per-prefix provenance/status: [replay-per-prefix-not-run.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\replay-per-prefix-not-run.json>).

## Priority (c): Stage2 context result

The 32,768-context stage was **not reached**. Requested17,408 was never ready; no supported workload context was demonstrated. Model loading completion is not readiness. The startup admission test passed, but subsequent profiling stalled under the crawl definition. No 4/6/8/10/12 GiB rung or context increase was launched after the first OTHER.

## Priority (d): viability numbers

Text-only prefill/decode tokens/sec, the16,384-input/1,024-output probe, supported/max exercised context, and episode wall time are **unmeasured**. Peak physical VRAM of24,117 MiB refers to initialization only. No episode ran. Forty turns at4,096 thinking tokens yields163,840 thinking tokens; adding1,024 answer tokens each yields204,800 generated tokens. A hypothetical fixed16,384 input at every turn yields655,360 prefill tokens and the illustrative formula `655360/P + 204800/D` seconds. P and D were not measured; context growth, tool time and transfer overhead are unknown. No numerical time estimate is justified.

## Freeze, source admission and deviations

The approved supervisor fingerprint is **`4a1eb9c0b0dd00a1a80aba88002712507e0361630efc873594e9d4b613c312d2`**. It equals the v3 snapshot entry and the current file hash. All five v3 scripts were copied byte-for-byte from the approved v2 set. CPU checks and baseline recording finished before the preflight snapshot, which was the final pre-run step. No frozen files changed afterwards. Snapshot SHA-256 `ba1eaed892b67f2cc9d140dabf7ccf5d8605de7ed8eb479e33aeda2ea7c48389`. The unchanged supervisor contains an internal `version:2` ledger field; the separate directory, v3 plan and direct owner authorization identify this as the v3 study. No script edit was made to relabel that internal field.

Fresh preflight verified all eight Kaggle Model V2 files by SHA-256/size against the retained immutable revision ca9d5250d08695be35f2d632b434938b6d4aecfe, all41 V25 versions with isolated overlay precedence, and14 installed exact-wheel source members. Critical pins remain vLLM0.19.1, transformers5.13.1, compressed-tensors0.15.0.1 and xgrammar0.2.5.post1. Shared-base metadata/records and prior evidence—including the entire selected v2 stop record—passed the final immutable-file guard. The retained overlay was reused with no package installation/modification. Dependency conflicts remain in [retained-overlay-pip-check.log](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\retained-overlay-pip-check.log>); no pin repair was performed.

CPU import/spawn passed with no model startup on import, one synthetic parent constructor, and zero child startup/receipt writes. Eleven synthetic classification checks and three admission-boundary checks passed. The coverage hook remained **removed entirely**; no load-path hook/custom worker was added. The unused post-load inspector retains only names and scalar metadata, deleting its transient parameter reference. Runtime logs confirmed text-only mode and Marlin compressed-tensors WNA16 kernel selection plus UVA offload. The post-load inspection for skipped vision modules and missing text meta parameters was **not reached**; artifact completeness and static vision exclusion do not establish that runtime proof. Exact source offload support is retained in [offload-source-index.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\offload-source-index.json>) and its accompanying wheel excerpts; source support and completed weight loading do not establish readiness/offload viability.

Flags were starter utilization0.90, image/video limits0, enforce_eager=True, max_num_seqs1, no prefix caching, chunked prefill enabled with2,048-token batches, speculation off, auto KV cache dtype, unchanged compressed W4A16 checkpoint, TP1 and retained LoRA8/rank128. Named deviations: local RTX4090/WSL/TP1 and local base with unproven hosted parity; text-only mode; eager execution; prefix cache disabled; CPU weight offload; Stage1 reduced context; planned offline raw next-token replay rather than served tool/harness execution. **Chunked prefill is the owner-designated negligible deviation; its actual performance effect is unmeasured.** The untouched Gemma4 tool/reasoning parsers and CT template were source/CPU verified. Retained temperature0.2/top_p0.95 and LOCAL-ONLY top_k64/seed0 provenance remain explicit in plan.json; no generation request reached them.

## Baseline and GPU ownership

The pre-run snapshot showed1,113 MiB used,22.486 GiB free. Immediately before the rung, used memory was **1077 MiB**, free **22.521484 GiB**, total **23.988281 GiB**. Admission required **21.839453 GiB** (`0.90*total +0.25`) and passed. No utilization change was made. Windows GPU owners at that rung follow; WDDM resident MiB are N/A and were not inferred. Linux compute-process baseline was empty. Full table: [01-stage1-offload02-ctx17408/baseline.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\01-stage1-offload02-ctx17408\baseline.json>).

| PID | GPU owner | Resident MiB |
|---:|---|---|
| 12640 | ShellExperienceHost.exe | N/A |
| 14556 | explorer.exe | N/A |
| 14696 | ShellHost.exe | N/A |
| 15040 | CrossDeviceResume.exe | N/A |
| 15088 | WidgetBoard.exe | N/A |
| 16092 | SearchHost.exe | N/A |
| 16232 | StartMenuExperienceHost.exe | N/A |
| 18780 | msedgewebview2.exe | N/A |
| 20108 | claude.exe | N/A |
| 20344 | Docker Desktop.exe | N/A |
| 21496 | TextInputHost.exe | N/A |
| 22352 | DCv2.exe | N/A |
| 22612 | Discord.exe | N/A |
| 22988 | Greenshot.exe | N/A |
| 26416 | claude.exe | N/A |
| 29200 | firefox.exe | N/A |
| 31856 | codex-computer-use-swift.exe | N/A |
| 32248 | firefox.exe | N/A |
| 32560 | ChatGPT.exe | N/A |

## Cleanup, accounting and proposed correction

The original terminal receipt's `owned_group_absent:false` is preserved. A separate later adjudication confirms owned group 10217 and manager 10206 absent, with an empty compute-process query. Final physical GPU memory was **511 MiB** at 2026-10-06T22:52:53.314349+00:00. No extra signals were needed during final verification; no unrelated processes were signaled. The reusable overlay `/tmp/ctproxy-owner-resume-2026-10-06` remains (3,021,622,248 logical bytes), with wheels/checkpoint/scripts/receipts retained. Final immutable guard passed; supervisor hash remains approved. V2 stop records, prior failures and approval denials were unchanged. See [cleanup-adjudication.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\cleanup-adjudication.json>).

The conservative inclusive window started 2026-10-06T22:38:00+00:00; report saved 2026-10-06T22:52:53.395426+00:00, 14.89 minutes later, below the2.5-hour cap. One supervised GPU constructor attempt took391.653049 seconds; its weight-load subsection took74.081514 seconds. Successful readiness, replay and viability requests: zero. Prior accounting is nested separately in [cumulative-cost-ledger.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\cumulative-cost-ledger.json>). No cloud launch, task dispatch, grader, production change, alternate model/runtime/quantization, FP8 KV, speculation or Kaggle submission occurred. Normal execution proceeded without a renewed approval denial or manual prompt; earlier denials remain preserved.

**Recommendation: stop v3 under the first-OTHER rule.** A proposed correction waits up to30 seconds for only the already-signaled owned group to disappear, records that wait, and includes it in rung timing; the existing stop assertion remains. Signals, admission, model flags, failure classes and stages remain unchanged. This addresses the observed immediate-assertion condition without assuming why group members persisted. Review [proposed-cleanup-wait.diff](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\proposed-cleanup-wait.diff>) and [proposed-change-review.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v3-2026-10-06\proposed-change-review.json>) before any freshly authorized continuation. **The proposal was not applied or executed**, and no frozen file was edited. The butler has left the clock running long enough to expose the latch; he has not moved it.
