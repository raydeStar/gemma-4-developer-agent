External reference bundle: MUHAMMED IDRIS BIN YACOOB's v24, public score 0.24 on the author's account (one draw; his ledger shows v17 scoring 0.17 and then 0.13 on resubmission).
Files downloaded byte-for-byte on 2026-10-27 from the author's Kaggle dataset muhammedidris28/gemma4-agent-runs, path agents/v24/ (uploaded 2026-10-20). License: Apache-2.0 (dataset page). Copy with hashes: research/external/20261027/muhammedidris28_gemma4-agent-runs_v24/SHA256SUMS.

Differences from ext-budgetaware-v2 (v2):
- sampling: temperature 0.2 -> 1.0, adds top_k 64 (top_p 0.95, max_output_tokens 8192, thinking 4096 with thoughts carried: unchanged)
- tools: the six core tools only (v2 also declares the three graph tools)
- prompt: 3,240 bytes (v2: 6,323), "operational discipline": exact contract strings, one git grep, reads <= 120 lines, a source edit by tool call 12, one check and one repair, always submit_patch, submit at once under 90 s left
- eval_config.yaml: byte-identical to v2 (28 calls / 8 min / 240 s / 80 turns)

Staged 2026-10-27 (Claude, owner OK) as a C+ candidate for leftover Friday quota: a swing20 screen against v2. Not a promotion candidate.
