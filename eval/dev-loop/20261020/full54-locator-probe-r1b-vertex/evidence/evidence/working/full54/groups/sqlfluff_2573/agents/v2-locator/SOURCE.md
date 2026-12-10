Derived from submissions/ext-budgetaware-v2 (Igor Zharov, "Gemma 4 | Budget - Aware Coding Agent v2",
Apache License 2.0;
https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2, Version 10, public score 0.22;
provenance in ext-budgetaware-v2/SOURCE.md). agent.yaml (plus one skills entry) and configs/sampling.yaml are unchanged.
Modified 2026-10-20: added skill g4-locate and its prompt lines (calls 1-2: install, locate; then read the
top symbol range and edit). eval_config.yaml unchanged.
The g4-locate installer follows the TMPDIR/workspace pattern of yiyu0716's g4-edit installer
("G4 v19 complete harness source", Apache License 2.0). locate.py is new.
