# v2-c32-7m-k1024 (2026-10-26, Claude)

v2-c32-7m (exact archive 12034feb...) with configs/sampling.yaml thinking_config.thinking_budget 4096 -> 1024. Nothing else changed: prompt (still says 28 tool calls and 8 minutes), tools, eval_config (32 calls, 7 minutes, 80 turns), temperature, top_p, max_output_tokens 8192 and include_thoughts are byte-identical to v2-c32-7m. The harness sends the budget as extra_body.thinking_token_budget (allowed range 0-32768). Purpose: the thinking-light lever on the c32 line. The trace upper bound on summed agent time saved at 1024 is 13.3% on c32 traces (5.5% on episodes that ended before the time cap), method of research/r21-reset-20261026/FRONTIER section C4. Thoughts cut at the budget can spill into visible text, so the real saving is lower. A paired screen decides. Staging: eval/dev-loop/20261027-thinking-light/.

---
# v2-c32-7m (2026-10-26, Claude)

v2-c32 (exact archive 306cbf42...) with eval_config max_time_minutes 8 -> 7. Nothing else changed: prompt (still says 28 tool calls and 8 minutes; the harness task prompt states the real 7-minute allowance), sampling, tools, 32 calls and 80 turns are byte-identical to v2-c32. Purpose: pay for c32's extra calls inside the 12 h wall (c32 and c32-lean both exceeded hosted runtime). Trace truncation of L4 runs r3+r4: -4.0% time vs v2 [-8.8, +1.0], solves -1 to -4 vs v2 by conservative rules; Google's patch chronology says c32's solves are mostly preserved. A paired screen decides. Evidence: research/r21-reset-20261026/ (FRONTIER, ASSESSMENT section 10), research/strategy-reset-20261026/GOOGLE_ASSESSMENT_2026-10-26.md.

---
# v2-c32 (2026-10-24, Claude)

Budget-Aware Coding Agent v2 (Igor Zharov, Apache 2.0, public 0.22; original SOURCE below) with eval_config max_tool_calls 28 -> 32. Nothing else changed: prompt (still says 28), sampling, tools, time cap and turns are byte-identical. Hypothesis (Google Antigravity review, research/r20-drawing-board-assessment-20261024.md; lever #4 in research/r20-reset-20261024/): 30% of v2 runs stop at the 28-call cap with time left; the harness budget_warning moves from call 18 to call 22. Cost estimate from v2 traces: about +3.0% mean task time.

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
