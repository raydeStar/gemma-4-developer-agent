# v2-shell (2026-10-31, Claude): Codex T1, shell-only workspace interface

v2 (author V10 bytes) with the tool list cut to run_command, get_status and submit_patch, exactly as specified by Codex as time donor "T1" in research/ai-briefs-20261029/REPLY_CODEX_CANDIDATES.md (graded C in research/ai-briefs-20261029/GRADES_2026-10-29.md; owner, 31 Oct: "Yes, build T1"). Prompt: the Locate sentence that offered read_file now reads source through run_command (sed ranges or bounded git grep); the first two Edit bullets now make every edit one quoted-heredoc Python script with a literal old string asserted unique. Nothing else changed: 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking (4096, include_thoughts) are byte-identical to v2, and HARD LIMITS keeps its original text. Hypothesis: removing read_file and edit_file removes malformed multi-argument edit calls and forces reads into batched shell commands, saving time without losing solves. Codex's own forecast: duration ~0.96 of v2, solves flat; target <= 0.92 with no solve loss. If it qualifies as a donor, Codex's candidate #1 (the same interface plus 32 calls) follows.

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
