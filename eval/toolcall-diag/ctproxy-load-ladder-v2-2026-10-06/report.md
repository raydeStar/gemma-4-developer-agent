# CT-PROXY load ladder v2 — pre-run integrity stop

**Stopped before the first GPU rung. Failure class: OTHER.** The post-admission guard rejected `ladder_manager.py` because its current SHA-256 differs from the frozen preflight fingerprint. I changed the draft supervisor ordering so an explicit OFFLOAD_UNSUPPORTED error takes precedence over the operational crawl class, while the preflight hashing process was still running. That was my mistake. The guard caught this sequencing error. No runtime package, model, shared base or historical receipt change caused it.

Exact blocker: `AssertionError: ('UNEXPECTED_FILE_CHANGE', '/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-load-ladder-v2-2026-10-06/ladder_manager.py')`. Full traceback: [pre-run-integrity-traceback.txt](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\pre-run-integrity-traceback.txt>).

| File | Frozen SHA-256 | Current SHA-256 |
|---|---|---|
| ladder_manager.py | `ff3112b7cc4d231b18312b5ed6e3a2b47bb55b03212e1c5988c1d0f557a1512f` | `4a1eb9c0b0dd00a1a80aba88002712507e0361630efc873594e9d4b613c312d2` |

The original frozen fingerprint file is unchanged. No reset, rebaseline, renamed launch, or rerun followed. A final read-only comparison checked all 193 frozen artifacts; only this supervisor mismatch was found. All other guarded model/wheel/source/base/policy/cohort/runner and historical files matched. See [immutable-files.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\immutable-files.json>) and [integrity-stop-and-cleanup.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\integrity-stop-and-cleanup.json>).

## Completed checks and unexecuted stages

The prior ladder's environment guard passed. v2 CPU import and spawn checks passed: no GPU frameworks loaded during import, no import writes, one parent synthetic constructor, zero child startup/receipt writes. The coverage hook remains completely removed, with metadata-only postprocessed inspection. Eleven synthetic failure classifications and three admission-boundary checks passed. Fresh CPU preflight verified all eight Kaggle V2 files by SHA-256 and size, all 41 V25 package versions and isolated precedence, and 14 installed exact-wheel source members. vLLM0.19.1, transformers5.13.1, compressed-tensors0.15.0.1 and xgrammar0.2.5.post1 remain pinned. The preflight's subsequent frozen-file guard failed as described above. See [preflight-receipt.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\preflight-receipt.json>), [CPU-checks-receipt.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\CPU-checks-receipt.json>), [control-checks-receipt.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\control-checks-receipt.json>).

The saved plan requests starter utilization0.90, no load-path hook, zero image/video, eager, one sequence, no prefix caching, 2,048-token chunked prefill, speculation off, default auto KV dtype, retained starter parser/template settings, and raw diagnostic sampling provenance. Chunked prefill is the named owner-designated negligible deviation; its actual performance effect remains unmeasured. Local RTX4090/WSL/TP1/shared-base parity remains unknown; offline raw observations differ from the hosted served harness. CPU offload support remains source-supported and runtime-unproven. No pins or scripts from earlier runs were changed. Existing dependency conflicts remain retained in the prior installation receipt; they were not repaired by changing V25 pins.

**Rungs attempted: zero.** Stage1 offload2/4/6/8/10/12 at17,408, Stage2 at32,768 through20, replay and viability were never entered. Per-rung outcome, seconds, baseline, framework weight GiB, NVML peak, offload and requested/achieved context therefore have no runtime rows. The earlier33.28 GiB figure was neither reproduced nor disproven in v2 because no model was loaded. No ADMISSION error, CUDA OOM, KV failure, offload incompatibility or crawl was observed in this run.

| Retained LOCAL-ONLY group | Scored |
|---|---:|
| Failure originals | 0 / 7 |
| Derived C01 substitutions | 0 / 5 |
| Clean controls | 0 / 5 |

The unchanged cohort hash is `57d27100da4656b38370875b5cdb7b857037d0a4f45a778857ed759cf1fab266`. Exact context/token/template provenance remains in the retained cohort; no hosted failure frequency is inferred. No raw top-20 observations, measured prefill/decode rate, context-readiness result or episode-time estimate exists. Forty turns times4,096 thinking tokens gives163,840 thinking tokens; any wall-time conversion requires a measured decode rate. No episode, task dispatch, grader, submission, production change, speculation, alternate model/quantization or FP8 KV cache was used.

## Baseline, ownership, accounting and cleanup

Initial read-only GPU snapshots showed1,058 MiB, then1,109 MiB as app state changed. At cleanup (2026-10-06T22:36:54.478637+00:00), physical NVML used **1090 MiB**, free 22.509 GiB, total 23.988 GiB. The v2 admission formula would require 21.839 GiB free, but no rung was admitted or launched after the file guard stopped. The full Windows GPU owner table is saved in [integrity-stop-and-cleanup.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\integrity-stop-and-cleanup.json>); WDDM resident memory per owner is N/A. No exact per-process residency is inferred.

No owned diagnostic process remains, Linux compute-process query is empty, and no process was signaled. The overlay remains `/tmp/ctproxy-owner-resume-2026-10-06` (3,021,622,248 logical bytes), along with wheels, shared base, checkpoint, corrected drafts and receipts. No rebuild is needed to inspect the stopped setup.

The inclusive window began 2026-10-06T22:30:00+00:00 and report was saved 2026-10-06T22:36:54.952817+00:00, 6.92 minutes later, within the2.5-hour cap. New GPU constructor/inference time and attempts: zero. Prior clocks, GPU failures and approval denials remain unchanged and nested separately in [cumulative-cost-ledger.json](<C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\toolcall-diag\ctproxy-load-ladder-v2-2026-10-06\cumulative-cost-ledger.json>). There was no new GPU execution approval request or denial; GPU launch was never attempted.

**Recommendation: stop under the authorized first-OTHER rule.** The concrete blocker is the supervisor draft/fingerprint sequencing mismatch. Review the two hashes and the minimal priority change before any freshly authorized ladder. This report preserves the interrupted v2 history rather than silently restarting it. The butler changed the lock while its key was being copied; the guard correctly objected.
