# R1: LoRA feasibility under the 12 h wall (owner research + Claude check, 2026-10-15)

## Verified locally from the official source (`official/src/adk_submission/adk_submission/server.py:723-734`)

- vLLM gets `--enable-lora --max-loras max(8, n) --max-lora-rank 128` **only when the submission ships adapters**. Bundles without adapters pay no LoRA cost.
- Submissions cannot change vLLM flags. The research found no submission-side override, and the code builds the flags from fixed `VllmConfig` defaults.
- Our 10-10 probe used the same flags (`dev/kaggle-bench/dataset/bench_main_gemma.py:173`). So the measured **~20% decode slowdown (31.7 vs 39.7 tok/s), independent of rank,** is representative of the scorer.

## From the owner's research

- **Nir Aberman's thread "Question about LoRA" (10-14):** the body, the crash trace, the workarounds and any staff reply were not readable.
  - The crash mechanism offered (warm-up OOM from LoRA buffers at rank 128 / 8 slots) is a plausible inference from vLLM/NIM documentation, not his post.
  - The workarounds named (`--max-num-seqs`, `--enforce-eager`, lower max-loras/rank) are all scorer-side, so a submission can't apply them.
- **Merged weights are not allowed.** Only PEFT adapters on one of the four fixed base aliases.
- **No public post links a specific adapter bundle to a score.** "The top is LoRA-trained" is still a claim.

## Verdict

- Model decode is ~98% of task time. v5c runs ~5.17 min/task, which is 10.5 h (120 tasks) to 11.2 h (129). With +20% that becomes **12.5–13.5 h, over the wall.**
- **A 31B LoRA is only viable if per-task time is cut ≥20% at the same time** (for example tighter call/time caps, costing solves), or if the adapter itself makes runs cheaper (fewer tokens and calls). Both are speculative.
- There is also the unconfirmed warm-up-crash risk.
- **Recommendation: shelve paid LoRA generation.** Revisit only if:
  - (a) the hosted v5c run shows large time slack, or
  - (b) a structural change cuts v5c's time per task by ≥20% without losing solves.
- **Side note from the official README (§669):** the organizers suggest a read-only analyzer sub-agent, wrapped as an `agent_tool`, to keep file reads out of the root agent's context. That targets our #1 failure (re-reads after compaction). Candidate after v5e.
