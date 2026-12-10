# Sprint 0 (2026-10-24): gates for lever #1 (concurrent second attempt)

Owner approval: 2026-10-24 morning, "Go ahead with Sprint 0", then "ok now for both the local and kaggle gpus".
Context: [r20 assessment, section 6](../../../research/r20-reset-20261024/ASSESSMENT_AND_PLAN_2026-10-24.md).

## M1: decode slowdown under concurrency, Kaggle 4×L4 (scorer hardware)

**Files.** All under `m1-batch-probe/`:
- `m1_probe.py`: the probe.
- `cpu_check.py`: fake streaming server; PASS 7/7, recovers an injected 6% slowdown.
- `make_kernel.py` and `kernel/`: private kernel `raydestar/gemma-m1-batch-probe-l4`.
- `prompts.json`: built by `build_prompts.py` from our own v2 traces.

**Runtime.**
- Same offline runtime as `gemma-heldout-bench-l4`: `offline_runtime.py` sha-pinned, competition wheelhouse, vllm 0.19.1.
- Scorer vLLM flags: TP 4, gpu_memory_utilization 0.80, max_model_len 32768, gemma4 tool and reasoning parsers, enable_thinking. No adapters, so no `--enable-lora`.

**Measurement.**
- Streamed generations with `ignore_eos` and 512 tokens, from v2-sized prompts (~6K/10K/13.5K tokens).
- Conditions:
  - solo;
  - 2, 3 and 4 concurrent requests released together;
  - mixed: one long decode while a second client sends prefill-heavy short calls.
- Blocks are interleaved twice, then a closing solo block checks for drift.

**Kill rule (fixed before launch).** Median TPOT at 2 synchronized requests:
- more than 1.10× solo: close lever #1;
- 1.10× or less: proceed to M2's result.

The mixed ratio is reported alongside. Request errors make the run INCONCLUSIVE; there are no retries.

**Cost.**
- About 3 min install, ~10 min vLLM start and ~10 min measuring: a ~25-min session, ≈ 1 Kaggle GPU quota-hour.
- The probe has a hard stop at 40 min. Worst case is ~55 min, ≈ 2 quota-hours.
- $0. One attempt.

## M2: ParallelAgent behaviour in the real harness, local RTX 4090

Plan and cost recorded in `m2-parallel-harness/PLAN.md` before launch.
