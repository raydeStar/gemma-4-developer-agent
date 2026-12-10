# v2-k1024 (2026-10-26, Claude)

ext-budgetaware-v2 (the v2 anchor bytes: archive 6ff73d10..., upload 57671612) with configs/sampling.yaml thinking_config.thinking_budget 4096 -> 1024. Nothing else changed: prompt, tools, eval_config (28 calls, 8 minutes, 80 turns), temperature, top_p, max_output_tokens 8192 and include_thoughts are byte-identical to v2. The harness sends the budget as extra_body.thinking_token_budget (allowed range 0-32768). Purpose: the thinking-light lever. About 75% of v2 decode tokens are thinking; the trace upper bound on summed agent time saved at 1024 is 14.3% (6.3% on episodes that ended before the time cap), method of research/r21-reset-20261026/FRONTIER section C4. Thoughts cut at the budget can spill into visible text, so the real saving is lower; the one measured think2048 run cut v2 agent time 4.9% against a 6.1% bound. A paired screen decides. Staging: eval/dev-loop/20261027-thinking-light/.

---
External reference bundle, reconstructed byte-for-byte from the FILES dict of
https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2 (notebook Version 10)
("Gemma 4 | Budget - Aware Coding Agent v2", Igor Zharov, user flexonafft). Page shows: Public Score 0.22, Best Score 0.22 (V10). License: Apache 2.0 (notebook page,
checked 2026-10-17; kernel-metadata.json carries no license field).
Adapts matterhorn3838 "Gemma 4 SuperAgent" (see ext-superagent). Output zip sha256 6ff73d104725cc31deadd18787f3f55e5ce534889cec82387e3b280637d34887.
Extracted 2026-10-17 by AST parsing of the notebook source (not executed); every file matches
the notebook's published output submission.zip byte-for-byte. Raw pull + hashes:
research/external/20261017/ ; report: research/external-bundles-20261017.md.
For dev-loop comparison only. Not our work; credit the author if any part is reused.

sha256:
680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4  agent.yaml
916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531  eval_config.yaml
571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926  configs/sampling.yaml
7f8dde62578a247ffbfc1a519b712ae65849fcfae1ee70c49e0628cab74cbef6  prompts/system.md
