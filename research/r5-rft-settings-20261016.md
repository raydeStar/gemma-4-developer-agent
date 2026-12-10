# R5 (owner research, 2026-10-16): RFT settings for a 60-150 trajectory dataset — digest

Medium trust: many citations are 2026 papers we can't verify, and its Gemma model comparisons (e.g. "Gemma 4 27B") don't match the real lineup. Use it for direction, not numbers.

Changes to PLAN_LORA_RFT_2026-10-16.md:
1. **Selection: keep both successes per task (Cap=2)**, not only the faster one. Below ~1,000 trajectories, quantity beats quality filtering (Han 2026). Order by repository. Never drop a resolved task for being long; mask its bad turns instead.
2. **Masking:** assistant turns only (thoughts + tool calls); mask failed or invalid tool-call turns but keep them, and their error output, in context. This is already `classify_attempt_examples`. Check that each example is not right-truncated: the final edit and submit turns must survive.
3. **Hyperparameters:** rank 32 / alpha 64 (rank 16 / alpha 32 if <= 80 trajectories), all linear projections, dropout 0, LR 5e-5 to 1e-4 with cosine decay and 10% warmup, effective batch 8-16, 2-3 epochs with a checkpoint per epoch. Current `train_qlora.py` defaults (rank 64, LR 1e-4/3e-4) are too hot for this size.
4. **Biggest technical risk: train/serve quantization mismatch.** We train NF4 QLoRA, while the scorer serves W4A16 compressed-tensors. Preferred fixes, in order:
   (a) train the LoRA directly on the same W4A16 checkpoint (no drift);
   (b) train on the BF16 base (needs ~80 GB);
   (c) NF4 as a fallback, never merged.
   We already serve the adapter unmerged in vLLM, which is good. This was also the leading suspect for v8b.
5. **Expectations:** about 120 trajectories gave +3.8 to +6.4 points in SWE-Gym (32B, from a 7% base). Watch for a rising empty-patch rate and loops after SFT.
6. **Round 2:** no naive re-sampling. Either difficulty-gated (tasks with low pass@1, K=8-16, masked) or a short GRPO pass.

Evening-check ideas, to grade later (not yet tested):
- **ExecCritic:** weak-model generated tests *hurt* (61.2 -> 57.3). A plausible cause of grounded-repro's drop. A trace check is possible: did the reproducers assert the real requirement?
- **RETRACE:** a reviewer that hasn't seen the issue describes what the patch fixes, then that description is compared with the issue. Reported +7.0 / +3.6. Plain self-review was worse than baseline. It costs extra calls, so timing matters.
