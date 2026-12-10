# Bounded Q4 target-logprob replay

Completed **12/69 distinct prefix evaluations** in one model load: 8 original contexts and 4 deliberate C01-system counterfactuals. The frozen cohort remains 32 failures plus five clean controls. Higher precision is NOT_RUN. This measures raw target probabilities; **MTP draft/acceptance and the historical filtered sampling distribution were not exercised**. All 32 causal classifications remain UNCLASSIFIED.

Leading hypothesis: on the measured frozen failure pairs, the local Q4 target continues to prefer backtick-comma over the closing delimiter under both original and C01-system context. This supports a conditional target-model preference as the proximate envelope explanation for those measured prefixes, rather than missing schema delivery. It does not establish MODEL under all configurations: higher precision and the actual MTP/sampler paths are untested, and unmeasured failures remain unavailable.

`P` = `C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp`; `F` = `C:\Users\Ayric\Documents\Codex\2026-10-06\task\logprob-replay-2026-10-06` (frozen static diagnostic); `D` = `C:\Users\Ayric\Documents\Codex\2026-10-06\task\target-logprob-run-2026-10-06` (this run). Previous reports are preserved. New deliverables belong under `P/eval/toolcall-diag/logprob-replay/target-run-2026-10-06/`.

## Admission, clock and execution

The fresh inclusive clock began **2026-10-06T18:00:44+00:00**; the owned evaluation child exited at **2026-10-06T18:53:13.623673+00:00**. Evaluation stop was fixed at **2026-10-06T18:55:44+00:00**, reserving five minutes for report/cleanup/delivery before **2026-10-06T19:00:44+00:00**. The final inclusive completion time is recorded separately in the delivery-stop receipt; child exit alone is not reporting completion. The clock was not restarted. Normal permission review admitted the single native target replay; no earlier denial was bypassed. Resource information was owner-reported: prior 128 GB total RAM, 22% used (approximately 100 GB headroom), 3% VRAM use, competing owned process stopped. No denied CIM query was repeated or replaced by another access method. The independently permitted GPU snapshot before loading was 22,002 MiB free.

Configuration: existing Q4_0 target GGUF, same installed runtime DLL directory; all target layers on GPU; context 32,768; batch 1,024; microbatch 256; eight decode/batch CPU threads; flash attention on; f16 K/V cache. One model loaded. No auxiliary draft model or sampler was loaded. No repair token was generated. Native batch decode computes frozen prefixes and reads the last full-vocabulary logits. The C++ source, executable, job file and runtime DLL hashes are in the raw artifact.

Execution receipt: `D/completion-receipt.json`; 12 completed evaluations, child exited **True**, native cleanup **False**, watchdog deadline stop **False**, exit code 4294967295. Stop/error events: [].

Early owned-process stop: `D/early-stop-receipt.json` records 2026-10-06T18:53:10.2991113Z and reason: Twelve prefixes completed; next full prefix unlikely to finish before unchanged evaluation deadline. Stop early for reporting, cleanup and parent decision before inclusive cutoff. The original finite plan and deadlines were preserved. An incomplete in-flight prefix has no RESULT and was discarded. This deliberate stop explains the nonzero exit code; it is not an execution retry or deadline extension.

Observed per-prefix durations range 85.5–269.6 seconds. The first 11,232-token control took 256.0 seconds. GPU telemetry during it showed 100% utilization and 219 MiB free; this is a memory-pressure/performance observation, not a profiling proof of the slowdown. Fresh full-context computation was slower than the earlier cached prompt increments. The fixed budget was honored; unavailable rows were not retried or filled with inferred numbers.

## Exact bindings and probability semantics

Historical inputs use `F/frozen-token-prefix-supplement.json`: saved original prompt IDs followed by the saved generated IDs strictly before the selected token. All 37 selected points are original token boundaries. At model load the runtime tokenizer confirmed `<|"|>` maps to `[52]`. The historical failing token is **8347**, the complete piece `` `, ``; it is not a backtick-only token. The five clean edits use the corresponding existing `new_string` closure. The C01 write’s content already closes correctly, so that quote is only an exploratory anchor for a missing-field failure.

The C01 counterfactual replaces only the first system chunk ending exactly before the first special tool-declaration token. The native wrapper verifies that the old chunk equals the decoded historical token prefix and that the replacement tokenizer output roundtrips byte-for-byte. All suffix IDs, including the entire historical generated thought/tool prefix, are retained. Already-C01 cases are aliases, not additional forwards. The complete historical IDs and replacement text are frozen in `D/jobs.json`; the tokenizer/library hash and deterministic construction code bind the counterfactual. The full runtime-generated replacement ID arrays were not separately emitted, which limits independent audit of that internal array beyond the enforced byte-roundtrip and construction guards.

Each reported logprob is `logit(id) − logsumexp(all 262,144 target logits)`, with a stable full-vocabulary double-precision normalization. ID 52 and the historical emitted ID are read explicitly even when absent from the top 10. No outside-top-10 probability was fabricated. Temperature, top-k/top-p, penalties, grammar, token suppression and MTP draft acceptance were not applied. Historical temperature 0.2/top-k 64/top-p 0.95 are context metadata, not the distribution computed here. Teacher-forced full-prefix batching can differ numerically from historical incremental execution; exact historical logit identity is unverified.

Requested config a/b distinction: the original Q4 target score is shown for both as a **shared target-only observation**. Pure target forward has no MTP path to switch off. It cannot demonstrate MTP-on/off causality or a current accepted-token distribution. Config c is a deliberate C01-system counterfactual. Config d remains NOT_RUN: no compatible higher target quant is present, and none was downloaded or converted. A higher-precision assistant file is an auxiliary model, not a target alternative.

## Per-case probability table

Read-only scope of completed observations: Astroid. A case with no completed native RESULT has no logprob measurement. Scores are local target-only observations and cannot be attributed to the Kaggle/hosted parser or execution runtime without that separate identity evidence.

Cells show delimiter rank, full-vocabulary probability/logprob, and probability of the recorded historical emitted token. Complete top-10 IDs/pieces/logits/logprobs for every measured cell are in `D/raw-logprobs.json` and line-indexed `D/results.jsonl`. Unavailable means unmeasured, never probability zero. b shares a’s target score with unexercised MTP; d is unavailable for every row.

| Case | Role | a/b shared raw Q4 original | c raw Q4 C01 system | Operational category |
|---|---|---|---|---|
| K01 C01/Astroid/0023 | clean_control | rank 1; P=0.81716539; logP=-0.20191377; emitted P=0.81716539 | rank 1; P=0.81716539; logP=-0.20191377; emitted P=0.81716539 (unchanged alias) | CONTROL |
| K02 C01/Astroid/0039 | clean_control | rank 1; P=0.99949467; logP=-0.0005054558; emitted P=0.99949467 | rank 1; P=0.99949467; logP=-0.0005054558; emitted P=0.99949467 (unchanged alias) | CONTROL |
| K03 C01/Astroid/0041 | clean_control | rank 1; P=0.99972056; logP=-0.00027948237; emitted P=0.99972056 | rank 1; P=0.99972056; logP=-0.00027948237; emitted P=0.99972056 (unchanged alias) | CONTROL |
| K04 C02/Astroid/0014 | failure | rank 2; P=0.26231647; logP=-1.3382036; emitted P=0.7326265 | rank 2; P=0.32653662; logP=-1.1192132; emitted P=0.66974004 | UNCLASSIFIED_ALL_CONFIGS |
| K05 C02/Astroid/0015 | failure | rank 2; P=0.00046038634; logP=-7.6834445; emitted P=0.99950465 | rank 2; P=0.00046255814; logP=-7.6787383; emitted P=0.99949592 | UNCLASSIFIED_ALL_CONFIGS |
| K06 C02/Astroid/0016 | failure | rank 2; P=0.00058518929; logP=-7.4435752; emitted P=0.9991856 | rank 2; P=0.00061264968; logP=-7.3977173; emitted P=0.99918896 | UNCLASSIFIED_ALL_CONFIGS |
| K07 C02/Astroid/0017 | failure | rank 3; P=0.00014328937; logP=-8.8506444; emitted P=0.99966696 | rank 2; P=0.00016058079; logP=-8.7367134; emitted P=0.99964914 | UNCLASSIFIED_ALL_CONFIGS |
| K08 C02/Astroid/0018 | failure | rank 2; P=0.00036334874; logP=-7.9201475; emitted P=0.99925589 | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K09 C02/Astroid/0021 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K10 C02/Astroid/0022 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K11 C02/Astroid/0023 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K12 C02/Astroid/0024 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K13 C02/Astroid/0025 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K14 C02/Astroid/0026 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K15 C02/Astroid/0033 | clean_control | UNAVAILABLE | UNAVAILABLE | CONTROL |
| K16 C02/Pydicom/0021 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K17 C02/Pydicom/0022 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K18 C02/Pydicom/0024 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K19 C02/Pydicom/0025 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K20 C02/Pydicom/0026 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K21 C02/Pydicom/0027 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K22 C02/Pydicom/0028 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K23 C02/Pydicom/0029 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K24 C02/Pydicom/0030 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K25 C02/Pydicom/0031 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K26 C02/Pydicom/0032 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K27 C02/Pydicom/0033 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K28 C02/Pydicom/0034 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K29 C02/Pydicom/0035 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K30 C02/Pydicom/0036 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K31 C02/Pydicom/0037 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K32 C02/Pydicom/0038 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K33 C02/Pydicom/0039 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K34 C02/Pydicom/0040 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K35 C02/Pydicom/0041 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_INCOMPLETE |
| K36 C01/Pydicom/0012 | clean_control | UNAVAILABLE | UNAVAILABLE | CONTROL |
| K37 C01/Pydicom/0003 | failure | UNAVAILABLE | UNAVAILABLE | UNCLASSIFIED_POINT |

Sanitized result-index evidence (one-based line numbers in `D/results.jsonl`):

- `D/results.jsonl:1` — slot-01-C01-pylint-dev__astroid-1196-0023, original: top token 52, delimiter rank 1, delimiter logP -0.201913772842.
- `D/results.jsonl:2` — slot-01-C01-pylint-dev__astroid-1196-0039, original: top token 52, delimiter rank 1, delimiter logP -0.000505455799388.
- `D/results.jsonl:3` — slot-01-C01-pylint-dev__astroid-1196-0041, original: top token 52, delimiter rank 1, delimiter logP -0.000279482372118.
- `D/results.jsonl:4` — slot-02-C02-pylint-dev__astroid-1196-0014, original: top token 8347, delimiter rank 2, delimiter logP -1.33820360255.
- `D/results.jsonl:5` — slot-02-C02-pylint-dev__astroid-1196-0014, C01_system: top token 8347, delimiter rank 2, delimiter logP -1.11921318729.
- `D/results.jsonl:6` — slot-02-C02-pylint-dev__astroid-1196-0015, original: top token 8347, delimiter rank 2, delimiter logP -7.6834445421.
- `D/results.jsonl:7` — slot-02-C02-pylint-dev__astroid-1196-0015, C01_system: top token 8347, delimiter rank 2, delimiter logP -7.67873831142.
- `D/results.jsonl:8` — slot-02-C02-pylint-dev__astroid-1196-0016, original: top token 8347, delimiter rank 2, delimiter logP -7.44357519767.
- `D/results.jsonl:9` — slot-02-C02-pylint-dev__astroid-1196-0016, C01_system: top token 8347, delimiter rank 2, delimiter logP -7.39771726369.
- `D/results.jsonl:10` — slot-02-C02-pylint-dev__astroid-1196-0017, original: top token 8347, delimiter rank 3, delimiter logP -8.85064437733.
- `D/results.jsonl:11` — slot-02-C02-pylint-dev__astroid-1196-0017, C01_system: top token 8347, delimiter rank 2, delimiter logP -8.73671338166.
- `D/results.jsonl:12` — slot-02-C02-pylint-dev__astroid-1196-0018, original: top token 8347, delimiter rank 2, delimiter logP -7.92014746133.

## Classification counts and limits

Operational categories over the 32 failures: {"UNCLASSIFIED_ALL_CONFIGS": 4, "UNCLASSIFIED_INCOMPLETE": 27, "UNCLASSIFIED_POINT": 1}. Causal categories: **UNCLASSIFIED 32**. `CONFIG_SENSITIVE_Q4_SYSTEM_CONTEXT` records a measured top-1 change across original/C01 context. `SAMPLING_CRITERION_RAW_Q4` records the user’s raw-top-1/historical-emission condition, not a proven sampler mechanism. `UNCLASSIFIED_ALL_CONFIGS` prevents calling MODEL under all configurations when higher precision and the actual MTP path remain untested. Unavailable or ambiguous points cannot be classified.

| Context/config | Defined failures measured | Delimiter top-1 / historical token differs | Delimiter not top-1 | Unavailable or ambiguous failures | Proven MODEL under all configs |
|---|---:|---:|---:|---:|---:|
| original | 5 | 0 | 5 | 27 | 0 |
| MTP_off_target_alias_of_original | 5 | 0 | 5 | 27 | 0 |
| C01_system | 4 | 0 | 4 | 28 | 0 |
| higher target quant | 0 | 0 | 0 | 32 | 0 |

## Raw characters and rejection feedback

The static findings remain unchanged: raw backtick-comma appears at all 31 defined C02 failure points (31/32 including the ambiguous write = 96.9%). The ten raw characters immediately before the point are `  continue` (11), `on as exc:` (9), or ` self[key]` (11); no preceding-window/last-character pattern reaches 80%. Backticks are present before sanitization, not introduced by the published synthetic illustration.

For 31 failures with a later ordinary call, exact rejection JSON is present in the incoming tool message and the native backend prompt, wrapped as `response:<tool>{value:<|"|>…<|"|>}`. One final Pydicom rejection has no subsequent model call. Next-call recurrence remains 28 repeated, three non-repeated, one unavailable; among C02 cases with a next call it is 28/30. No new agent/tool trajectory was executed. Verbatim feedback and per-case source coordinates are preserved in the earlier static report and copied without rewriting into each row of the new raw artifact.

## Integrity and STOP

A concrete optional next experiment is a separately authorized **10-minute inclusive continuation**, with one additional target-model load and exactly three frozen prefix forwards: original C02/Pydicom/0024 (2,477 tokens), its C01-system counterfactual (2,464 tokens), and original C02/Pydicom/0030 (4,704 tokens). These span both Pydicom pre-point character windows absent from the completed Astroid measurements. At the observed approximately 47 tokens/sec, 9,645 prefix tokens imply about 3.4 minutes of compute, leaving load/report/cleanup time within a bounded 10 minutes; this is an estimate, not guaranteed performance. The current immutable one-load/deadline guard cannot simply be extended. This continuation would require explicit approval for a new load and finite plan, and has not been prepared or launched. It would test whether the observed local preference extends across repositories and character windows; it would not resolve higher-quantization or actual MTP effects. Completing the whole frozen cohort at this throughput is not a modest extension.

Post-stop permitted GPU telemetry: {"taken_utc": "2026-10-06T18:53:39.6421910Z", "query": "nvidia-smi timestamp,index,memory.total,memory.used,memory.free,utilization.gpu", "csv": "2026/10/06 12:53:39.628, 0, 24564, 1259, 22880, 16", "owned_child_already_exited": true}. This confirms the allocation state after the owned child exited; it does not claim that native graceful cleanup ran when its receipt is false.

Fifteen-minute/static receipts, prior denials, frozen 37-case contexts, both previous reports and accounting are preserved. Original token prefix file hashes, native input bindings and prior report hashes were rechecked. Only the authorized read-only target diagnostic ran. No agent tool dispatch, graders, containers, network, installation/download, repair generation, candidate edits, schema/verifier/prompt changes in production, submission or automatic follow-on occurred. The owned model process exited; native graceful free is unconfirmed after the bounded stop; process-exit cleanup and post-stop GPU telemetry are recorded separately. No model service was started. STOP after report/raw delivery and Library copies.
