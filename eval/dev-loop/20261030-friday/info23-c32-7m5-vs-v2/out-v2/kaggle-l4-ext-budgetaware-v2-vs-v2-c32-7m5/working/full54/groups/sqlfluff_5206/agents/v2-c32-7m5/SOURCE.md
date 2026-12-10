# v2-c32-7m5 (2026-10-29, Claude)

v2-c32 (exact archive 306cbf42...) with eval_config max_time_minutes 8 -> 7.5. Nothing else changed: prompt (still says 28 tool calls and 8 minutes, as in c32; the harness task prompt states the real allowance), sampling, tools, 32 calls and 80 turns are byte-identical to v2-c32. Purpose: keep c32's gain while buying back part of its time. Trace truncation of c32's four paired runs: 0 of 20 solved c32 episodes made their last edit after 7.5 of 8 scaled minutes (3 of 20 after 7.0); c32 time x0.96 at 7.5 min (x0.92 at 7.0, which matched c32-7m's measured -8.5%). Expected total duration ~0.96-0.99 x v2: likely still above the 0.95 queue line, but nearer the hosted cliff than c32 (~1.03). Proposed by Gemini (with other changes, dropped here) and graded in research/ai-briefs-20261029/GRADES_2026-10-29.md.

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
