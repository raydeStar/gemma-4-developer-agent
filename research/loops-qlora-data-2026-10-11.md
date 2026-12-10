# Loops, quantized LoRA, training data: owner research (2026-10-11 ~08:00 MDT), mapped to our plans

| Finding | Our action |
|---|---|
| Google's Gemma 4 default sampling: temperature 1.0, top_p 0.95, top_k 64 (all uses incl. agentic) | `submissions/v4-gemmasampling` queued locally on the sometimes panel (2 passes) after v4 vs v4-temp06. The 2026-10-09 bf-gemmasampling 2/8 predates the local edit-escape fix (39% edit failures then), so it does not count |
| Strongest Gemma 4 loop reproductions are grammar-constrained JSON on vLLM/xgrammar (whitespace loop; BF16 too), not QAT/AWQ | Not our case: our loops are free-text thinking; tool calls go through the gemma4 parser (no grammar). Sampling stays the lever we control |
| presence/frequency penalties: loop breakers, not defaults; repetition_penalty also hits prompt tokens (bad for exact copying) | Keep penalties at 0. A retry-time penalty needs a harness hook we do not have |
| Harness watchdog for repeated identical tool calls | Scorer harness is fixed; only prompt/skill-level mitigation possible |
| NF4-trained adapters are not quantizer-portable; train against the deployment quantization (GPTQ-LoRA via PEFT/GPT-QModel; QA-LoRA/LQ-LoRA) | LoRA v9: train on the competition's W4A16-ct weights dequantized to bf16 (exactly what vLLM computes with), no NF4; rank 16, attention-only, shorter sequences (memory test first: ~62 GB of weights on an 80 GB A100). Merge-then-quantize is not allowed (we must ship an adapter on the given base) |
| Teacher-trajectory rejection sampling works at scale (SWE-smith 5k Claude traces -> 40.2% Verified at 32B; R2E-Gym 34.4%); on-policy RL helps after (DeepSWE 42.2%); best = hybrid | v9 data: teacher + Gemma's own exact-engine successes, weighted to own. Our failure is more likely quantizer mismatch + aggressive adapter than teacher data per se |
| Kaggle runtime-budget facts could not be verified from primary sources | Keep our own paired timing (v4 ~1.05x budget-fit's time) |
