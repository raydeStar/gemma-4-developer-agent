Derived from submissions/ext-budgetaware-v2 (Igor Zharov, "Gemma 4 | Budget - Aware Coding Agent v2",
Apache License 2.0;
https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2, Version 10, public score 0.22;
provenance in ext-budgetaware-v2/SOURCE.md). agent.yaml (plus one skills entry) and
configs/sampling.yaml are unchanged.
Modified 2026-10-20 as a learning probe ("does run_skill_script work in the hosted container?"):
- added skill skill-probe (prints SKILL_OK and `git -C /workspace rev-parse HEAD`);
- prompt: a FIRST CALL section (run the probe; without SKILL_OK, submit_patch with no edit) and the
  hard-limit line now says 7 minutes;
- eval_config.yaml: max_time_minutes 8 -> 7 (pays for the probe turns); 28 calls, 240 s, 80 turns kept.
