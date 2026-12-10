# Unfamiliar-repo tactics: owner research (2026-10-10), graded against our traces

Source: owner's research report "Unfamiliar-Repository SWE Agents Under Tight Budgets" (pasted 2026-10-10 ~13:00 MDT).
It cites SWE-agent (ACI ablations, failure taxonomy), Agentless (hierarchical localization, skeletons, validation),
AutoCodeRover (AST search, SBFL), ExecutionAgent (environment setup), RGFL 2026 (localization counterfactuals),
SWE-Effi (cost of failed trajectories) and a 2026 study of agent-written tests.

## Numbers that matter for us

- SWE-agent search interface: summarized search 18.0% vs iterative search 12.0% vs no search 15.7% (SWE-bench Lite).
  File viewer 100 lines 18.0%, 30 lines 14.3%, whole file 12.7%. Editor + lint 18.0% vs editor 15.0%.
- Failure taxonomy (SWE-agent, 248 unresolved): ~52% incorrect/overly specific implementation, 23.4% failed edit recovery.
- Agentless: skeletons beat whole files for localization (58.33% vs 53.67%); reproduction tests 27.0% -> 32.0%.
- RGFL: better file + element localization lifted Agentless 51.6% -> 58.2%.
- SWE-Effi: failed runs cost ~4x the tokens/time of successful ones; no futility detection.
- Agent-written tests: strong models differ hugely in test writing (83% vs 0.6% of tasks) at similar resolve rates.

## Our own evidence (exact hosted engine, Kaggle runs 16+17, bf-verifyskill4 = v4, 32 runs)

- First source edit by call 12: 18/22 pass. At call 13 or later: 3/10. 7 of v4's 11 failures are late editors.
- Calls before the first source edit: passes 6.9 (3.7 reads, 2.9 greps); failures 15.5 (7.0 reads, 6.6 greps).
- The late runs are the research's "iterative search" pattern: `grep -n "def X" file` -> `read_file file [N-]` ->
  `grep -n "def Y"` -> ..., two calls per hop, with repeated reads of the same window (rich_4079, rich_3777) and
  malformed `read_file` arguments (fastapi_14356: line numbers inside `filepath`, three wasted calls).
- Skills are reliably called: v4 made 36 `run_skill_script` calls in 25 of 32 runs. The graph tools never were.

## Grades (grade = evidence the targeted failure is real and large on hosted x plausibility x cost)

| Grade | Tactic | Our verdict |
|---|---|---|
| **A-** | One-call symbol lookup (definitions + call sites + related tests + file outlines) as an ADK skill, made the first call | Targets the largest v4 failure class (late first edit). Delivery channel proven (skills get called). CPU-testable. **Built: `submissions/bf-lookup`** (v4 + `skills/lookup`, prompt section 1 rewritten). Mechanism check on free engines started 13:10 MDT |
| C | Repo triage / test-command discovery (pytest/tox/nox/CI detection) | Competition sandboxes come with dependencies installed, and verify-fix already finds and runs the nearby tests. Revisit only if hosted logs show environment failures |
| C | "Never repeat a failed action 3 times" / no re-reading the same window | Real in our traces (duplicate reads) but prompt-only rules have a poor record here (bf-counter). Lookup removes most of the reason to re-read |
| C- | Explicit hypothesis state before more exploration | Prompt-only, like self-counting (ignored 52/53 steps). Not built |
| D | Budget checkpoints at calls 3-4 / 7-9 / 10-12 / 16-20 / 25 / 28 | Already have "edit by 12, no exploration after 28"; finer checkpoints need self-counting, which the model doesn't do |
| done | One discriminating reproduction instead of a test ritual | That is v4's verify-fix (one differential check, nearby tests) |
| done | Lint/syntax gate after edits | verify-fix `SYNTAX_ERROR`; hosted edit failures 3/55 |
| D | SBFL, multi-candidate generation + voting | Needs coverage tooling / far more than 36 calls |
| n/a | Compact history (last 5 observations) | The scorer's harness owns compaction |
