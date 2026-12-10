bf-lookup2 (2026-10-11): bf-lookup with the lookup call's `args` example reworded and the script tolerant of stray
quoting. Nothing else changed.

Why: on vLLM 0.19.1 (the scorer's engine) bf-lookup's example list, written as backticked JSON, made the model emit
args:[`["None", "return_type", "routing.py"]`] and vLLM's gemma4 tool parser (_parse_gemma4_array) loops forever on
any array item that is not <|"|>-quoted and contains a bracket: the API server froze for the rest of the run (Colab
bench, 2026-10-11; py-spy stack and arguments in raydestar/gemma-colab-bench hang-dumps/). On the scorer that would
stall every remaining task. The prompt and SKILL.md now name the example items in plain words; lookup.py strips
quotes/backticks and unpacks a JSON list passed as one item (JSON-quoted items reach the script with their quotes).

bf-lookup (2026-10-10): bf-verifyskill4 + one ADK skill, `lookup` (skills/lookup/scripts/lookup.py), made the first
tool call by the prompt (section 1 rewritten; nothing else changed).

Why: on the exact hosted engine (Kaggle runs 16+17), v4's failing runs spent 15.5 calls before their first source
edit (7.0 reads, 6.6 greps) vs 6.9 for passing runs, mostly `grep -n "def X"` then `read_file` hops; first edit at
call 13+ passed 3/10 vs 18/22 by call 12. Research (2026-10-10, unfamiliar-repo tactics): SWE-agent's summarized
search beat iterative search 18.0% vs 12.0%; Agentless skeletons beat whole files. One lookup call returns full
definitions, call sites, related tests and file outlines for up to 6 names.

Lineage: ext-budgetfit-v5 (Wilmer E. Henao, Budget-Fit Single Agent V5, Apache 2.0) -> bf-tools36 v2 -> bf-verifyskill4.

2026-10-12: bf-locate derives from bf-lookup2, adding deterministic BM25 locate, a locate-first workflow, and the isolated v4-editguard recovery rule. Original verify-fix, lookup, model, sampling and budgets are retained. CPU recall evidence and prospective evaluation plan: eval/handoff-20261012/.
