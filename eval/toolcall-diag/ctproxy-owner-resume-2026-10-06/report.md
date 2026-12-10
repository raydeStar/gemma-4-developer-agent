CT-PROXY — BLOCKED. Exact blocker: LOAD_300S_INTERRUPTED.

Direct owner authorization was executed through the normal tool path. The earlier automatic-review denial remains unchanged. No renewed denial or manual approval prompt surfaced.

Completed: current Hope process/overlay check; exact saved starter no-deps force-reinstall of 41 V25 wheels; V25 import/precedence and unchanged installed-source admission; guarded CPU spawn/import check; one GPU-only text-only load with parent-owned receipts and physical NVML telemetry. Critical pins: vLLM 0.19.1, Transformers 5.13.1, compressed-tensors 0.15.0.1, xgrammar 0.2.5.post1. The official checkpoint and parsers remain retained. pip-check exits 1, including xgrammar Transformers<5 versus 5.13.1, ADK/base version conflicts, and unused harness dependencies; full negatives are in overlay-pip-check.log.

| Attempt | Outcome | Seconds | Sampled physical peak MiB | Verified memory error |
|---|---|---:|---:|---|
| A1-gpu-only | LOAD_300S_INTERRUPTED / LOAD_STARTED | 303.465 | 24112.0 | False |

Framework loading reported 33.28GiB in 76.804494s. Framework allocation and physical VRAM are distinct. The raw framework loading statement and timed NVML device samples are retained with line anchors. The NVML maximum is a 2-second sampled whole-device maximum, not a continuous process-exclusive peak.

Not invoked: no verified memory-error trigger. A timeout/bootstrap failure is not OOM.

The coverage hook returned 1082 loaded text parameter names. Its 360 unmatched names are V25 runtime attention placeholders initialized by create_weights and deleted during postprocessing; they do not establish missing checkpoint weights. The frozen r1 inspector used an overly strict pre-postprocessing assertion. That scaffolding flaw is preserved and explicitly annotated; no successful postprocessed inspection is claimed.

Cohort groups remain separate: failure_originals 0/7 measured; derived_C01_substitutions 0/5 measured; clean_controls 0/5 measured. Raw top20 entries exist only for actual measured rows. Context/template/tokenizer identities remain bound to retained LOCAL-ONLY origins; these are not hosted failure-frequency observations.

Throughput/context/episode: 17408 configured; actual support unproven. Unavailable without measured prefill/decode rates. Forty 4096-token thinking budgets total 163840 thinking tokens. With an assumed 1024 answer tokens per turn, generated total is 204800. For 16384 input tokens per turn: estimate seconds = 655360/prefill_tps + 204800/decode_tps, excluding tool time and context growth. Combined 16384+5120 does not fit configured 17408; this is extrapolation only, not a supported episode.

Starter deviations: RTX4090 TP1 local base parity UNKNOWN; zero image/video limits text-only; eager execution; context 17408 versus starter 32768; offline one-token raw logprob observations versus starter served harness; prefix caching disabled for throughput isolation; A2 CPU weight offload only if invoked; Diagnostic worker wraps unchanged Gemma4 loader to record text-weight coverage before postprocessing; no package file changes or worker receipt files. No HOSTED-EXACT claim.

Cleanup: owned groups absent=True. Reusable isolated overlay/cache and scripts are retained at /tmp/ctproxy-owner-resume-2026-10-06 and the dated artifact directory. Shared base metadata and prior time/failure/denial records recheck unchanged; no unrelated process was killed. No alternate model/runtime, fresh tasks, graders, dispatch, production change, fingerprint execution or Kaggle submission occurred.

Time: 684.387s upper-bound wall duration from conservative 21:47 UTC start ; 45-minute inclusive cap 22:32 UTC. New owned GPU supervisor duration 303.465s. Prior cost and failure receipts remain separate.

ct_worker_guard_correction-DRAFT.py has four CPU synthetic checks only; frozen executed runner/worker unchanged, no further GPU execution authorized

STOP; preserve this result. Any further execution needs a separately bounded authorization and a source-grounded admission fix if applicable.