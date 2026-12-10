# 0.22 cluster research (Codex/ChatGPT, 2026-10-14; owner-pasted summary)

The original findings were written outside this workspace. This is the owner-pasted summary, condensed by Claude.

- **No verified public 0.20–0.22 notebook since 10-10.**
  - Titles claiming 0.24 have no native score metadata.
  - The Budget-Fit family is still verified only at 0.18.
- **Arithmetic.** Public split is 58 tasks, so 13/58 = 0.224 and 14/58 = 0.241. 18 teams sat at 0.22 by 10-14.
- **Likely cause: no scorer change.**
  - Queue-delayed and recovered scoring (10-09 → 10-12; staff: Dustin, thread 747519).
  - Convergence on the public Budget-Fit / contract-first recipe: six tools (graph removed), early edit, 8192 output, thinking 4096, 28–36 calls / 8 min.
- **Top teams.** Yurnero and Yike Xu have disclosed nothing substantive.
- **LoRA.**
  - No evidence of it in verified top submissions.
  - Participant report (Nir Aberman, 10-14, not staff-confirmed): LoRA bundles fail at vLLM sampler warm-up on 4×L4 (vLLM 0.19.1 CUDA-graph specialization), while the base bundle scores. Three workarounds were shown.
  - A public Budget-Fit V3 note: rank-16 LoRA solved 2/32 vs 4/32.
- **Suggested deltas.**
  1. Remove the graph tools, alone.
  2. Contract-first plus edit-by-call-12.
  3. 28 → 36 calls.

  v5a already has all three, plus our verifier fixes.
