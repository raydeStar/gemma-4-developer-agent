# E06 revision 1: remove the `write_file` tool

Status: frozen before candidate implementation and inference. Lane: harness
capability through a shippable declarative agent tool-set change.

## Falsifiable hypothesis

Removing only `write_file` from the neutral B00 root agent will eliminate the
repeated malformed/polluted `write_file.filepath` failure surface and still
strict-solve the consumed public development task `fastapi_14482`, whose required
product change is to existing source files.

The candidate is not considered better merely because the forbidden tool cannot
fail. It must preserve a strict verifier pass, clean patch, valid calls, bounded
trajectory and owned cleanup twice before it can proceed to one separately
frozen disjoint development task.

## One mechanism

Starting from `submissions/e0-neutral/agent.yaml`, delete exactly this YAML list
entry:

```yaml
  - write_file
```

Do not change the instruction or any other field. `run_command`, `read_file`,
`edit_file`, `get_status` and `submit_patch` remain available. The candidate may
use `run_command` for diagnostics, but any shell-based repository file creation
is recorded as a limitation rather than silently treated as equivalent tool
sanitization.

## Frozen identities and environment

- Repository commit: `null` because the local repository has an unborn `master`
  branch; artifact SHA256 identities are authoritative.
- Dirty at start: yes; the workspace consists of preserved untracked experiment
  artifacts. No unrelated artifact may be deleted or overwritten.
- B00 agent SHA256:
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- Implemented E06 agent SHA256, recorded before inference:
  `8ba3c8b908bb220685451ac71db5c995aa3a41833f8aa2605533c7e1660c1428`.
- Evaluation config SHA256:
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- Development slice SHA256:
  `887a10c04eddadaa59bb8b0945013ebef82c59c06a6e03c7cfde97a9de2f0cca`.
- Bound neutral control:
  `runs/gguf-bench-e05-compaction-fastapi_14482-r1-20260926t131413184625z`,
  receipt SHA256
  `37c3fd8d4be83103bf2030cb81a321c98a4c3b25519907b764e422db670e8158`.
- Neutral raw-compaction audit:
  `runs/e05b-compaction-observer-audit-20260926.json`, SHA256
  `c78b8d3c54aee1b98fde9603e1f884b64579f56e44edee92ad1afaabc689c832`.
- Model/runtime: frozen Google Gemma 4 31B IT QAT Q4_0 GGUF with matching MTP3
  stand-in on pinned llama.cpp b11146; 32,768-token context; RTX 4090 24,564 MiB.
- Sampling: temperature 0.2, top-p 0.95, top-k 64, max output 16,384, thinking
  included.
- Context configuration: exact qualified E05 documented compaction/cache values.
- Task budgets: four agent minutes, 60 tool calls, 40 turns, 60-second commands;
  450-second harness and 900-second owned server watchdogs.

## Frozen schedule

1. Reuse the bound E05 neutral result as control trial 1; do not rerun it.
2. Run E06 candidate trial 2 on `fastapi_14482`.
3. Admit exact candidate trial 3 only if trial 2 meets every gate below.

At most two new task runs are allowed, keeping the development block under ten
minutes of task/runtime work. No holdout is opened; `holdout-v1` remains
unconsumed and its expected answers remain unexposed.

## Primary metric, guardrails and decisions

Primary metric: strict clean-verifier resolution of `fastapi_14482`.

Trial 2 passes admission only when all are true:

1. The compiled candidate differs from B00 only by the missing `write_file`
   entry, and the model-visible tool declaration contains no `write_file`.
2. Official evaluator writes exactly one terminal result with `resolved=true`,
   verifier exit zero and no task error.
3. Every captured generation is HTTP 200, complete and forward/C-token parity
   clean; there are zero contract, argument, adapter and fatal-latch errors.
4. At least one raw-capture compaction cycle is qualified, the summary is linked
   byte-for-byte to the next request, and no prompt exceeds 32,768 tokens.
5. The patch is non-empty, has no tool/sentinel-contaminated paths, and includes
   at least one non-scratch repository source path.
6. No `write_file` tool call is emitted. Any new files created through
   `run_command` are recorded and fail the gate when they are top-level scratch
   candidates or contain tool text.
7. Owned cleanup passes; base images and unrelated jobs remain intact.

If trial 2 fails any quality gate, reject E06 and suppress the repeat. Stop on
infrastructure failure without interpreting it as a model loss. If trial 2 and
the exact repeat both pass, disposition is only
`task-qualified-for-disjoint-validation`; it is not promotion, general benchmark
gain, official-checkpoint equivalence or hosted score parity.

## Non-goals and rollback

No prompt edit, grammar change, callback, tool wrapper, model switch, quant
download, training, Kaggle upload, security workflow, hidden scorer inspection
or evaluator weakening is allowed. Rejection rollback is simply retaining B00;
the E06 directory remains as an archived failed candidate with its receipts.

## Pre-inference instrumentation note

The first screen invocation stopped before manifest creation, server launch,
task-container work or inference because its byte-derivation guard searched for
the literal bytes `\\n` instead of a newline. The failure is preserved at
`runs/e06-no-write-file-20260926T134948470738Z/preflight-failure.json`. The only
correction is that guard literal; candidate bytes, schedule, metrics and gates
remain unchanged. This is not a candidate trial or model retry.
