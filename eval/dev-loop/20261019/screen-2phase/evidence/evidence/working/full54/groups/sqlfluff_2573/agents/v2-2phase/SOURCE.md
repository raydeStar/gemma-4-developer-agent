# v2-2phase (2026-10-19, Claude)

Two-phase agent (research/r11 idea 3, PLAN_2026-10-19 bet 2). Derived from Budget-Aware Coding Agent v2 by
Igor Zharov (Kaggle user flexonafft, Apache 2.0, public 0.22; original SOURCE below) and our v2-act rules.
The fixer prompt is v2's system prompt with the v2-act rules, re-cut for a fixer that starts from a plan.

Structure: root SequentialAgent `swe_two_phase` runs
1. `scout` (sub_agents/scout.yaml): read_file + run_command only, thinking 2048, include_contents none,
   output_key `plan`. Told to finish a plain-text edit plan within 10 calls (aim 6-8).
2. `fixer` (sub_agents/fixer.yaml): run_command, read_file, edit_file, write_file, get_status, submit_patch;
   v2 sampling (thinking 4096); include_contents none; instruction templated with {problem_description},
   {hints?}, {plan?}. Its first call should be the edit.
Both have disallow_transfer_to_parent/peers so they run SingleFlow (no transfer_to_agent tool).
v2's three graph tools are dropped (v2 told the model never to use them).
eval_config is v2's (28 calls / 8 min / 240 s / 80 turns), shared across both agents.

Harness facts verified from adk_submission 0.2.13, swegemma 0.2.11, google-adk 1.36.1 (2026-10-19):
- Sub-agents share one session. include_contents none = context starts at the latest user or other-agent
  event, so the scout sees the task prompt and the fixer sees only the scout's final message (plus its
  instruction). A token-threshold compaction event is authored 'user', so after a compaction the fixer's
  context restarts at the summary (the 5 retained raw events before it are not shown).
- A continuation nudge re-runs the root SequentialAgent from the scout (no resumability on the harness App).
  The scout's {plan?} block turns that into one tool-free turn that re-emits the plan with a RESUME line.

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
