# bf-fast6 (2026-10-17, Claude)

Budget-Fit V5 (Wilmer E. Henao, Apache 2.0; original notes below) with speed-only changes from research/r7-hosted-timing-model-20261017.md (safe budget) and r8:
- max_time_minutes 8 -> 6 (prompt budget line updated); max_tool_calls stays 28
- thinking_budget 4096 -> 2048, max_output_tokens 8192 -> 4096

Predicted hosted wall ~10.5 h vs budget-fit ~11.9 h (12 h limit).

---
External reference bundle, copied byte-for-byte from the FILES dict of
https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent?scriptVersionId=355310852
(Wilmer E. Henao, "Gemma 4 Agent: Budget-Fit Single Agent", Version 5, Public Score 0.18, Apache 2.0).
Copied 2026-10-08 for dev-loop comparison only. Not our work; credit the author if any part is reused.
