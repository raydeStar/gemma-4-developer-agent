# R3 prepared experiment — 2026-10-05

**CPU_READY_GPU_HELD.** R3 is a prepared, unrun continuation. Efficacy remains
INSUFFICIENT_EVIDENCE and the unchanged rubric remains **[2,3,3,3,3] = 14/25**.
No repository-task screen, qualification, upload or promotion is admitted.

## Resulting behavior

The R2 attempt failed during native `/apply-template`, before generation, because
its exported assistant histories contained `reasoning_content: null`. R3 omits
only those null fields for both arms. Null content, actual reasoning text, tool
calls/results, sampling, prompt instructions and evaluator limits are preserved.
The exact archives remain B00 `85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d`
and candidate `07a9ecada28fa61003249d93ed201d744c7c93148a4cc4ecd13c8e33112df40c`.

This is a separately identified runtime comparison. R2 and its negative outcome
remain intact. The corrected wire requests do not alter either submission archive.
The narrow discovery exception still asks whether the existing replay instruction
improves first-action adherence without accepting invalid fixtures.

## CPU evidence

- Both exact archives compiled through the actual v28 bridge and tools using a
  fake provider/sandbox. Ten checks passed. All twelve fresh unmodified exports
  match R2; the corrected copies match the declared omission exactly.
- The canary links the existing pinned `server-common.obj`, calls its actual
  `oaicompat_chat_params_parse`, renders the GGUF template, and tokenizes through
  the pinned native runtime. Its load is vocabulary-only, zero GPU layers, MTP
  disabled, with no model context, tensor weights, server or generation call.
- All **26 expected native outcomes** passed: twelve original requests rejected,
  twelve corrected histories rendered/tokenized, real reasoning with null content
  accepted, numeric reasoning rejected. A second vocabulary decoder independently
  reproduced token IDs and verified the complete forward prompt bytes. The native
  batch took **0.678 seconds**, excluding compilation and earlier preparation.
- **15 fake-provider owner/transport checks** passed. They cover complete-panel
  repeat gating, losses, ties, truncation, interrupted request accounting, missing
  CPU evidence, template/token mismatches, timeout without retry, malformed output,
  output/context limits, symmetric normalization and owned cleanup before any
  generation is admitted. See `cpu-owner-receipt.json` for the measured duration.
- The unchanged schema-1 promotion gate returned **BLOCKED** for an invented
  zero-run fixture. No real efficacy evidence was supplied or manufactured.
- The sealed default launch preflight passed. Launching with `--execute` alone
  refused before any service start. These two checks took **17.124 seconds**,
  including full artifact hashing. `readiness.json` retains their output hashes.

Two native build errors were corrected during CPU preparation: a missing aggregate
initializer and an unavailable DLL export. All three build logs remain present;
the successful build links the existing server parser object directly. These are
engineering checks, not model outcomes or automatic experiment retries.

## Frozen execution

Use the existing qualified Q4_0 GGUF/MTP local profile and identical v28 wheels for
both arms. `runtime.json` pins the complete dependencies used by the native canary
as well as the original model/server assets. The server argv and all sampling
settings are unchanged. Local GGUF/Windows CUDA/MTP results do not establish
hosted CT/vLLM equivalence or leaderboard lift. Synthetic continuations bypass
the full ADK session, sandbox and compaction paths.

The six invented fixtures retain their original adjacent paired order: twelve
first-panel requests, then twelve exact-repeat requests only if the first complete
panel has at least one strict win, zero losses, invalid outputs, infrastructure
errors or truncations. A win must repeat on the same fixture. No retry,
substitution or post-outcome edit is permitted.

Bounds remain **480 aggregate request seconds, 120 setup seconds, 30 cleanup
seconds**, 384 completion tokens per request, 9,216 maximum completion tokens,
and zero provider/server retries. The new live transport check issues at most
24 template/tokenizer calls during the existing setup ceiling, each bounded by
five seconds and an 8 MiB response cap. It checks every corrected history against
the native CPU prompt, grammar fields and exact token IDs before generation.
A mismatch stops the attempt, preserves the transport receipts and all unrun
continuations, and cleans up the owned process. Identity/health checks are also
inside setup. The separate launch preflight's hashing time precedes those bounds.

Default dry-run preflight, with no service or inference:

```powershell
.\.venv-kaggle\Scripts\python.exe experiments/replay-adherence-2026-10-05-r3/launch.py
```

Only after an explicit R3 GPU-ready continuation decision and a fresh passing
preflight, with at least 21,500 MiB free VRAM:

```powershell
.\.venv-kaggle\Scripts\python.exe experiments/replay-adherence-2026-10-05-r3/launch.py --execute --gpu-ready-authorized
```

Outputs are create-only `runs/` and `results.json` under this study. Read the result
and transport/capture receipts; a zero launcher exit alone does not prove success.
Each generation retains its physical-request accounting, completion tokens,
termination, tool declaration hash, raw response and first-action verdict.
Transport calls have a separate non-generation request count. This probe returns
no repository patch and runs no real task verifier.

## Preservation and next decision

All **91 protected files, 137 prior artifacts, 36 R2 sealed inputs and 82 completed
transport-audit inventory entries** were rechecked unchanged. R2's complete current
artifact map is separately pinned. No task bodies, hidden tests, quarantine or
holdout content were opened. No model service, Docker task, GPU inference, upload,
publication or shared-tool/Sir code change occurred in this preparation block.

Live HTTP transport and generation remain unproven until the authorized attempt.
False-rejection rate, controlled repository repair gain and leaderboard value
remain unknown. The CPU timings do not demonstrate a process speedup.

The next step is the single bounded frozen R3 attempt. A repeated synthetic survivor
earns a rubric reassessment; repository-task testing still requires supported
admission and its own frozen protocol. A tie, loss or invalid outcome stops at the
unchanged gate. Keep all outcomes. Rollback means leaving this unrun package out
of subsequent execution; historical B00 and both prior attempts remain preserved.

The shared MIT tool's existing handoff/save/resume flow can retain this package's
identities. The older `dev/workflow.json` prepared check deliberately remains tied
to terminal R2; use the explicit R3 dry-run command above. Consumer policy continues
to own every scientific and execution decision.
