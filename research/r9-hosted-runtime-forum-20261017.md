# R9 (owner research, 2026-10-17): hosted-scorer runtime, from forum and public notebooks (digest)

Medium trust. Some details conflict with our own evidence: it says the container uses Python 3.13, while our scorer freeze shows 3.12. Its claims agree with r7 (research/r7-hosted-timing-model-20261017.md).

## Confirmed
- **Tasks run one at a time on one vLLM server (TP=4), about 120 hidden tasks.** The 12 h covers public and private together. Patch validation (~2 h with a patch on every task) is outside the 12 h. A run with no patches takes about 10 min of overhead. All models get the same limits (staff, #748287).
- **`timeout_seconds` is also the post-task pytest timeout for whole test files** (swegemma verification.py). Keep it at 240; lower values fail correct patches.
- **When either budget runs out, the working tree is graded as it is**, so an edit on disk counts without `submit_patch`.
- **Forum calibration (#746250):** about 5.5 min/task on average fits (120 × 5.5 = 11 h, plus 1 h overhead). Cutting calls from 50 to 25 cost 14 solves out of 50, so call cuts are expensive. This matches r7.
- **Staff (#744794)** say the wheelhouse now sizes LoRA dynamically (the KV-cache hang is fixed). Fewer adapters at lower rank leave more KV cache. A compaction issue, where tool results are lost and the model repeats calls, is "being looked into".
- **12B runs at about 67 tok/s, against 35 tok/s for 31B** on 4×L4.

## Public bundles above our 0.15
- **"Gemma 4 | Budget - Aware Coding Agent v2" (flexonafft), 0.22.** Budget-fit lineage through "SuperAgent" (matterhorn3838, 0.18), with the same limits (28 calls, 8 min, 240 s, 80 turns, temperature 0.2, top_p 0.95, 8192 output, 4096 thinking). Prompt additions: bounded independent shell searches, reading callers and tests, exact-match edit recovery, `timeout 150 python -m pytest <file> -x -q -k kw`, and at most 2 verify calls.
- **"Gemma 4 Baseline | LB 0.24"** and **"Gemma 4 Dev Agent lb024"**: listed, but the scores need checking.
- Being pulled and diffed, see research/external-bundles-20261017.md.
