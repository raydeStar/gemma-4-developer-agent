bf-lookup (2026-10-10): bf-verifyskill4 + one ADK skill, `lookup` (skills/lookup/scripts/lookup.py), made the first
tool call by the prompt (section 1 rewritten; nothing else changed).

Why: on the exact hosted engine (Kaggle runs 16+17), v4's failing runs spent 15.5 calls before their first source
edit (7.0 reads, 6.6 greps) vs 6.9 for passing runs, mostly `grep -n "def X"` then `read_file` hops; first edit at
call 13+ passed 3/10 vs 18/22 by call 12. Research (2026-10-10, unfamiliar-repo tactics): SWE-agent's summarized
search beat iterative search 18.0% vs 12.0%; Agentless skeletons beat whole files. One lookup call returns full
definitions, call sites, related tests and file outlines for up to 6 names.

Lineage: ext-budgetfit-v5 (Wilmer E. Henao, Budget-Fit Single Agent V5, Apache 2.0) -> bf-tools36 v2 -> bf-verifyskill4.
