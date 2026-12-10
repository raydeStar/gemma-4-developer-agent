# v2-reads60-envfix (2026-11-24, Claude): v2-reads60 plus a one-call env-fix skill

v2-reads60 (v2 plus the one bounded-read HARD LIMITS line) with a skill, `envfix`, that the prompt tells the model to run as its first tool call. The skill writes stand-ins for the test libraries `inline_snapshot` and `dirty_equals` into site-packages when they are missing, prints one status line and exits 0. Changed against v2-reads60: two lines in agent.yaml (`skills:`), one SETUP block in the prompt, the two skill files, this head. Tools, 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking are byte-identical. Owner, 24 Nov: "Yes, build it" (build and one paired test; no upload).

Why: research/public-scan-20261123/FINDINGS.md. One team reports 12, 12, 12 of 58 hosted with this skill on a sister setup against a family mean of 9.4. Its stated mechanism (unlocking tasks in grading) cannot hold: grading runs in a separate container that receives only the patch. What may hold: the agent can run test files it could not import before. Graded C+, a long shot.

Credit: the skill design is from the public Kaggle notebook jnliang/gemma4-envfix-020x3 (Mr.Liang). The two stand-ins are byte-identical copies of `test_deps_standins/` in the Kaggle dataset muhammedidris28/locbench-129, Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0), by muhammedidris28; raw copies and hashes in research/external/20261124-locbench-standins/. Their docstrings say "analysis only; not part of any submission": the author did not ship them in an agent. The license allows the reuse; whether to submit them is the owner's decision.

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
