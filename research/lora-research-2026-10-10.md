# LoRA research from the owner (2026-10-10 morning): graded summary and what changed

Source: the owner's research report pasted 2026-10-10 ~08:40. It answers the three questions in the 08:22 prompt:
SFT recipe, vLLM Gemma 4 LoRA, and edit reliability. It cites primary sources. The numbers below are the report's;
we have not re-checked the papers.

## Findings, graded against our own evidence

| Claim (report) | Grade | Our evidence / action |
|---|---|---|
| A few hundred good trajectories help a ~32B agent a lot. SWE-Gym: 491 traces took Qwen2.5-Coder-32B on Lite 3.0→15.3 and Verified 7.0→20.6. R2E-Gym 32B kept improving to 3.2K traces. | Strong (published) | Supports the plan. Pilot v4 has 262 public + 62 own. |
| Reasoning in the training target matters. SERA: 41.0% with reasoning vs 23.0% without. R2E-Gym: about +4 points. | Strong | Already done: reasoning kept, with loss on assistant reasoning and tool calls. |
| LoRA vs full fine-tune for agent policies | No matched evidence | QLoRA is forced on us; treat the gain as unknown until measured. |
| Rank 64 is the closest published policy-LoRA setting (SWE-Gym Moatless 32B, LR 5e-4, 5 epochs). | Moderate | **Default changed to rank 64**, rank 32 as challenger. |
| Successful on-policy data can hurt. SWE-Gym fell 15.3→8.7 when 868 self-successes (~64% of the mix) were added. | Strong warning (one study) | Our own share is 19% in v4. **Ablation built:** `sft_v4teacher` is the same 262 public examples without our 62. |
| Teacher/student style mismatch hurts | No evidence; cross-family distillation works repeatedly | Keep DeepSeek/Qwen reasoning as-is. Don't restyle it. |
| LR / epochs | Proposed search, not established | **Defaults now 2 epochs, LR 1e-4 (sweep 3e-4), a checkpoint every epoch.** Choose by held-out agent tasks, not loss (SWE-Lego: max-turn failures spiked after epoch 1). |
| **Stock vLLM 0.19.1 has no LoRA wiring for Gemma4ForConditionalGeneration** (vLLM issue #40693; fixed later, PR #39291). | Contradicted for Kaggle's image | **Our run 14 (2026-10-09) measured adapters taking effect** in the Kaggle GPU image: noise in lora_B shifted log-probs. Kaggle's vLLM is patched or newer. Untested there: all-linear adapters, the k_eq_v full-attention layers, and the alias-reset bug (#39815/#39816) that wipes an adapter silently. **LoRA probe 2** (committed 08:45) tests rank 32 and rank 64 all-linear adapters, the zero-B identity, the effect of a small noise adapter, and decode speed. |
| `max_lora_rank` sets LoRA buffer memory (128 reserves 4× of 32) | Strong (source) | The hosted config uses 128 whatever our adapter's rank, so we can't change it. KV-cache headroom: the probe server runs with the same setting. |
| Decode cost of rank-32 all-linear on 4×L4 W4A16 | Unknown | Probe 2 measures it. |
| Edit reliability: re-read the region, then use the smallest exact block that is still unique; on "not found", re-read rather than retry. | Mechanism verified, solve-rate effect unmeasured | A candidate prompt idea (both bundles lose 10–44% of edit_file calls). Grade it with the other ideas before testing. |
| MagicSword | Report could not find it | Our earlier mention came from the owner's morning research (forum post 747923). |

## Pilot plan after the research

1. Probe 2 must show that all-linear adapters load and change output on Kaggle. Without that, no training spend.
2. Colab pilot: `sft_v4` (324 train / 55 val; 4.1M tokens), rank 64, LR 1e-4, 2 epochs, a checkpoint each epoch: about 38 units.
   If units allow, `sft_v4teacher` with the same settings as the self-data ablation.
3. Evaluate each checkpoint as a bundle adapter on the Kaggle GPU bench, coinflip8 plus the run-17 mixed tasks, against the
   same bundle without the adapter. Record resolve rate, malformed or nonexistent tool calls, max-turn exhaustion, loops,
   edit failures, and empty patches.
