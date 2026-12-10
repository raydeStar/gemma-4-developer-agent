# v2r-nc-c44 (2026-11-09, Claude): operating-point grid

v2-reads60 (v2 plus the one bounded-read HARD LIMITS line) with thinking_budget 4096 with include_thoughts false (thinking stays on; earlier thoughts are not carried forward) and max_tool_calls 44. Nothing else changed: prompt (still says 28 calls, as in v2-c32), tools, 8 minutes, 240 s, 80 turns, temperature and top_p are byte-identical to v2-reads60. One cell of the thinking x calls grid (research/plan-20261109/build_grid.py; owner, 9 Nov: "Approved."). Question: does spending less of the clock on thinking or on re-sent thoughts, and more on calls, leave fewer episodes without an edit and solve more? No run of this bundle exists.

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
