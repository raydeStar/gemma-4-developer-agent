# M2: ParallelAgent behaviour in the real harness (local RTX 4090), 2026-10-24

Owner OK: "ok now for both the local and kaggle gpus" (2026-10-24 morning).

## What is being tested

The real swegemma 0.2.11 / ADK 1.36.1 / adk-submission 0.2.13 runner, in WSL with the subprocess sandbox and the
scorer's compaction settings, runs the bundles below.

- **`bundle-pair/`**: `ParallelAgent[primary, second]`.
  - **primary:** v2's prompt plus one "PARALLEL COLLEAGUE" paragraph, v2's tools, the only branch with `submit_patch`.
  - **second:** `run_command` and `get_status` only. It drafts a fix in a git worktree at `/tmp/second`, then hands it over with `git apply` only if the primary's tree is unedited.
  - Budgets: 48 tool calls (shared), 8 min, 120 turns.
- **`bundle-pair-noedit/`**: a test-only primary that never edits, with a 4-min cap. It forces the cap path.

## Already established on CPU (`cpu_check.py`, scripted fake model, real harness)

9/9 checks PASS (`cpu-check-20261024T*/cpu-check.json`).
- C1: both branches call the model concurrently. The primary's submit ends the task and cancels the second branch mid-call. No later requests and no live branch tasks.
- C2: at the time cap, the second branch's handed-over patch is graded and resolves.

The first CPU run is partly lost (an `rmtree` hit a Windows directory lock). Its finding is recorded: if no branch submits, the harness nudges and re-runs **both** branches, up to 3 times.

## This run (Gemma, local stand-in backend)

- Backend:
  - the frozen llama.cpp Q4_0 stand-in + MTP draft from 10-22;
  - `-np 2 -kvu` (two slots, one shared 32K KV pool), port 8024.
- The concurrent logging proxy (`par_proxy.py`) records branch, start, end and overlap for every request.
- Scenarios, one attempt each, no retries:
  - S1: synthetic, pair.
  - S2: synthetic, noedit (4 min).
  - S3: click_2397, pair.
  - S4: werkzeug_2692, pair.

  S3 and S4 are dev-loop training tasks. Their reference patches are blanked in memory and never read.
- **Checks** (`m2_driver.checks`):
  1. no infrastructure errors;
  2. concurrency observed;
  3. shared budget respected;
  4. no requests or live branch tasks after the agent returns;
  5. S2's handed-over patch is graded and resolves;
  6. trace saved.

  Also recorded: whether Gemma follows the second-branch protocol (hand-over APPLIED or SKIPPED) and the per-branch request counts.
- **Not tested here:** solve-rate effects, the scorer's Docker sandbox, and 4×L4 speed. Those are M1 and Sprint 1.

## Cost

- One owned GPU allocation, hard-capped at 60 min by an independent watchdog.
- Expected ~30–40 min: startup ~3 min, S1 ~4, S2 ~5, S3/S4 up to 14 each.
- $0. The GPU was free at check time (1.7 GB desktop use, no Unreal).
