# v2-reads60 (2026-11-01, Claude): bounded reads

v2 (author V10 bytes) with one line added to HARD LIMITS, after the full-suite line: every `read_file` call gives both `start_line` and `end_line`, at most 60 lines apart, with line numbers found first by `git grep -n` or `grep -n`. Nothing else changed: tools, 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking (4096, include_thoughts) are byte-identical to v2. Graded C+ in research/candidates-20261101/SHORTLIST_2026-11-01.md (owner, 1 Nov: "Yes, build it"). Hypothesis: 22% of v2's reads give no end line and carry 45% of read text; read_file is 73% of tool output and tool output 57% of context growth, so bounding reads delays and removes compactions (replay: 1.44 -> 1.18 per episode, about 2% of agent time) and may cut post-compaction re-read spirals. A static rule on a tool argument, the class the model follows.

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
