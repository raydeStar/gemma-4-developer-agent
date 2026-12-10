# LoRA speed probe on the scorer's real flags (staged 30 Oct 2026, Claude)

Owner, 30 Oct: "Run updated plan" ([SYNTHESIS_2026-10-30.md](../../../research/ai-briefs-20261030/SYNTHESIS_2026-10-30.md) §6). It is step 2 of the weekend order in [`../20261030-friday/README.md`](../20261030-friday/README.md).

## Why

LoRA on the 31B was shelved on 15 Oct because of a measured ~20% decode slowdown ([`research/r1-lora-feasibility-20261015.md`](../../../research/r1-lora-feasibility-20261015.md)). That measurement started vLLM with `--max-loras 8 --max-lora-rank 128`. The scorer's adk_submission 0.2.13 passes `--max-loras <number of adapters> --max-lora-rank <adapter rank rounded up>` instead (Codex, 30 Oct; confirmed in `server.py`). The 21 Oct RFT runs reported 30–45% slower generation, but on one Colab A100, not 4×L4. The cost on the scorer's hardware and flags is unmeasured.

## What it does

Kernel `raydestar/gemma-lora-speed-l4`, Kaggle 4×L4, internet off, competition attached:
1. Builds the harness runtime with the reviewed `offline_runtime.setup`, as the bench kernels do.
2. Runs [`probe.py`](probe.py), which starts vLLM three times through the scorer's own `VllmServer`. All three use the same requests: one at a time, streamed, unique prompts, thinking off, a forced output length.

| Condition | Adapter | Scorer flags (checked on CPU) |
|---|---|---|
| none | — | no `--enable-lora` |
| r8 | RFT adapter `rft_v2_r32_e2` sliced to rank 8 (same modules, all layers) | `--max-loras 1 --max-lora-rank 8` |
| r32 | the RFT adapter as trained | `--max-loras 1 --max-lora-rank 32` |

Requests per condition: 2 warm-up, then 5 × (~2K-token prompt, 768 tokens out), then 3 × (~16K-token prompt, 256 tokens out).

No bench dataset, no task data, no held-out input. Nothing is published except the kernel push. The probe never touches `raydestar/gemma-day-20261014`, so it does not interfere with the screens' one-at-a-time publish rule.

## Rule (fixed 30 Oct, before any result)

Decode overhead = median per-token time with the rank-8 adapter ÷ without − 1, rounded to 4 decimals.

| Overhead (rank 8) | Verdict | Next |
|---|---|---|
| ≤ 5% | **VIABLE** | LoRA on the 31B is open. A training plan follows; paid compute needs the owner's word |
| ≥ 15% | **CLOSED** | LoRA on the 31B stays shelved |
| between | **CONDITIONAL** | Only an adapter expected to cut tokens by at least the overhead is worth training |
| any condition fails to start or answer | **INCONCLUSIVE** | No retry; record it |

Rank 32 and the long-context overhead are reported alongside. They do not change the label.

## Cost

| | Session | Quota |
|---|---|---|
| Expected | ≈ 55 min: setup ~10, three vLLM starts ~10 each, requests ~4 each | ≈ 1.9 quota-h |
| Cap | probe cut off at 80 min, session ≈ 95 min | ≈ 3.2 quota-h |

## Checks

`python eval/dev-loop/20261030-lora-speed/cpu_check.py` → **19/19 PASS** ([`cpu-check.json`](cpu-check.json)). It covers:
- the kernel embeds the current `probe.py` (by hash) and compiles;
- metadata: 4×L4, internet off, competition attached, only the three datasets and the 31B;
- no task inputs;
- rank slicing: shapes, values, config; rank 32 copied byte-identically; slicing upward refused;
- the **scorer's own flag assembly** from the 0.2.13 wheel for all three conditions;
- the stream timing summary;
- the rule's boundaries (a floating-point bug at exactly 5% / 15% was caught here and fixed);
- prompt uniqueness;
- GPU release after a stop, which kills leftover workers if memory stays held.

Not checkable on CPU: whether vLLM 0.19.1 accepts `min_tokens`/`ignore_eos` in streamed chat requests, and whether the real adapter's config loads. Either failure shows up as INCONCLUSIVE with the error recorded.

## Launch and read-out

After the previous run shows COMPLETE, and only if the live quota covers the 3.2 h cap:
```
kaggle kernels push -p "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\eval\dev-loop\20261030-lora-speed\kernel"
kaggle kernels output raydestar/gemma-lora-speed-l4 -p eval/dev-loop/20261030-lora-speed/out-v1
```
The verdict is in `out-v1/lora-speed/result.json` (`verdict`, `r32_overhead`, `longctx_overhead`). Per-request timings and each server's command and log are alongside.

## Prediction (Claude, locked 30 Oct before any run)

| | Predicted | Actual |
|---|---|---|
| Rank-8 decode overhead | +12% (80%: +4% to +25%) | **+14.7%** |
| Verdict | VIABLE 15% / CONDITIONAL 45% / CLOSED 35% / INCONCLUSIVE 5% | **CONDITIONAL** |
| Rank-32 decode overhead | +18% (80%: +7% to +35%) | **+18.5%** |

**Basis:**
- vLLM's LoRA path adds kernels on every adapted layer even at one slot.
- Our 8/128 probe measured 20%. The A100 runs reported 30–45%, but with mixed adapter and base traffic.
- A smaller rank buffer should cost less, but not nothing.

## Result (30 Oct; kernel version 1 ran 21:57–22:29 MDT): **CONDITIONAL**, rank-8 decode overhead +14.7%

Outputs in `out-v1/lora-speed/` (`result.json`, per-request timings, each server's command and log). The probe ran 29.8 min, the session 32 min; cost **1.07 quota-hours**, under the 1.9 expected. All three servers started through the scorer's `VllmServer`, with the flags the CPU check predicted: no `--enable-lora` for none, `--max-loras 1 --max-lora-rank 8` and `1 / 32` for the adapters. vLLM logged "Loaded new LoRA adapter" for both, and every request named the adapter. The forced output length held: every request returned exactly the requested tokens. GPUs were empty after each stop; nothing had to be killed.

| | none | rank 8 | rank 32 |
|---|---|---|---|
| Decode, median ms per token (~2K-token prompt, 768 out) | 25.98 | 29.80 (**+14.7%**) | 30.79 (+18.5%) |
| Long context, median ms per token (~12K-token prompt, 256 out) | 28.20 | 31.92 (+13.2%) | 32.95 (+16.8%) |
| First token, ~2K prompt (s) | 0.990 | 1.025 (+3.5%) | 1.027 (+3.7%) |
| First token, ~12K prompt (s) | 8.36 | 8.64 (+3.3%) | 8.65 (+3.5%) |

Run-to-run spread within each condition was about ±0.1 ms per token, so the gaps are not noise. The 12K prompt was ~12K tokens, not the ~16K the README planned; the label uses decode only, so this does not affect it.

**What it means.** The 15 Oct shelving measured ~20% at 8 slots / rank 128. The scorer's real flags cut that only to 14.7% at rank 8, 0.3 points under the CLOSED line. The cost sits in decode; prompt processing is only ~3.5% slower. Codex's trace numbers (thought is 69% of completion tokens and ~55% of loop time) put generation at roughly 80% of agent loop time. That makes the episode slowdown ≈ 12% at rank 8. Under fixed per-task minute caps and the 12-hour wall, that is roughly one call in nine lost per task.

**Next, under the fixed rule:** LoRA on the 31B is worth training only as an adapter expected to cut generated tokens by at least ~15% without losing solves. The 21 Oct RFT adapter scored −5, and Codex found 0 of 112 solved v2 episodes with ≤ 25% thought share. Shorter thinking has so far gone with fewer solves, so no such adapter is in hand. Any training spend needs the owner's word.

