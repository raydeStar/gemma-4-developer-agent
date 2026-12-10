# LoRA rejection-sampling fine-tuning (RFT): main bet from 2026-10-16 (owner decision)

## Why

- **Every bundle scores ~16/54 on a single run:** budget-fit 16; the v5 family 12–19, mean ~16.5.
- **Across runs, ~22–25 different held-out tasks have been solved at least once.** The model can solve them, just not consistently.
- **RFT targets that consistency gap.** Generate many attempts on training tasks, keep Gemma's own **successful** trajectories, and fine-tune on them.
- **This is not the failed v7–v9 recipe**, which used teacher traces. RFT trains on the model's own successes.
- **Speed now permits an adapter:**
  - budget-fit runs 3.71 min/task and v5l 3.93 at Colab parity;
  - with the ~20% LoRA decode tax that becomes ~4.5–4.7;
  - the scorer's safe line lies between 3.71 (finished) and 5.17 (timed out);
  - the hosted v5l upload (57278072, 3.93 min/task) will calibrate it.

## Design (reuse the proven Colab bench pipeline)

1. **Training pool:**
   - Use the 202 qualified training tasks from 20 repos (Codex, `eval/dev-loop/20261014-morning/lora-inputs/`), kept disjoint from the 54 held-out tasks.
   - Convert them to the bench's held-out format: `tasks.jsonl`, `snapshots/*.tgz`, `env/<repo>/requirements.lock` and the src shim. Check them with gold/empty controls on Colab CPU.
   - The large dataset needs a per-file download (Kaggle won't serve one archive of more than 200 files / 6.8 GB).
2. **Generation:**
   - Run the v5l bundle (28 calls / 8 min) through the bench with `task_parallel` 3 and `time_scale` ~1.6. Parity doesn't matter here; volume does.
   - Use 2 attempts per task (two byte-identical bundle copies).
   - Traces carry thoughts, tool calls and tool outputs, and the official evaluator marks `resolved`.
3. **Selection:**
   - Keep resolved trajectories only.
   - Prefer the faster of two successes (fewer calls and tokens), so the adapter learns the efficient path. That is the "efficiency LoRA" idea.
   - Mask failed edits, invalid calls and identical repeats (`export_onpolicy_examples.classify_attempt_examples`, already fixed for vLLM's `reasoning` field).
4. **Rendering:** use `dev/lora/render_sft.py` (enable_thinking, final-turn thought fixes) with the scorer's chat template.
5. **Training:**
   - `dev/lora/train_qlora.py` on a Colab A100, rank 16–32, 1–2 epochs.
   - Check that the adapter names and shapes match the served model.
6. **Evaluation:**
   - Paired full54, v5l+adapter vs v5l, on the A100 at parity (time_scale 1, task_parallel 1).
   - **Gate:** +3 or more solves and mean min/task ≤ 4.6. Then a Kaggle 4×L4 or GCP timing check before any upload.

## Cost estimate (Colab units)

| Step | Estimate |
|---|---|
| CPU-runtime environment controls | ~1–2 |
| Generation, 202 tasks × 2 attempts at ~6 streams (~4.5 min/task-attempt, ~2.5 h wall) | ~20–35 |
| Training (~60–100 successes, ~1 epoch) | ~15–25 |
| Evaluation (full54 pair) | ~25–30 |
| **Total** | **~60–90 units**, inside the balance |

## Risks

- **Low yield.** ~30% success means ~60–120 trajectories from 404 attempts. If yield is low, add a third attempt.
- **Hosted adapter warm-up crash.** Participant report, unconfirmed. Mitigate with one cheap hosted adapter probe before relying on it.
- **Train/serve rendering mismatch.** Mitigated by the 10-14/15 render fixes. Check by rendering a captured request against the served tokenizer.

## Update 2026-10-16 evening (research R5 + R6)
- Selection: keep **both** successes per task (Cap=2) and mask bad turns; do not keep only the faster one. See research/r5-rft-settings-20261016.md.
- Hyperparameters: rank 32 / alpha 64, LR 5e-5 to 1e-4 with cosine decay and 10% warmup, 2-3 epochs, a checkpoint per epoch.
- **Train on the served checkpoint:** `train_qlora.py --base w4a16` (research/r6-lora-on-w4a16-20261016.md).
  - Base: the Hugging Face `google/gemma-4-31B-it-qat-w4a16-ct`, 23 GB, byte-identical to the Kaggle copy.
  - Pins: transformers 5.13.1, compressed-tensors 0.15.0.1, peft 0.21.2.
  - Needs the **80 GB** A100 at 16K max length; on the 40 GB card it fits only ~8K.
  - The pre-change trainer is archived at dev/lora/archive/.
- **k_eq_v fix:** vLLM dropped the V-side LoRA on the 10 full-attention layers. Export now mirrors k_proj into v_proj. This is a second suspect for v7-v9.
- Before full evaluation: run a cheap vLLM probe confirming the 840-tensor adapter loads and the mirror matches transformers.

## Result 2026-10-18: RFT adapter shows no gain
Full54 at scorer-pressure scaling (A100-80, delivered time_scale ~0.50; both arms run concurrently on the same server): v5l + rft_r32_e2 solved 12/54, v5l alone 11/54. Paired: 4 wins, 3 losses, 47 ties, sign test p=1.0. The adapter made fewer calls (20.3 vs 22.9) but had equal wall time per task (4.14 min), more time-cap hits (34 vs 22) and more empty patches (12 vs 7). So the LoRA per-call slowdown ate the call savings.
**Verdict:** no measurable gain, consistent with public reports (validation loss falls, repairs don't rise). The v2 retrain lane is parked. The adapter and pipeline are kept (dataset raydestar/gemma-lora-rft-adapters-20261017), and the corrected dropped-attention check is still undone.
