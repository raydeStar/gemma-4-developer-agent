# R12 (owner research, 2026-10-19): fixed pipelines vs agent loops at the ~30B scale (digest)

Medium trust: the comparisons are cross-system, not controlled A/Bs.

- **Short staged pipelines match or beat long loops at 32B:**
  - SWE-Swiss-32B, localize once then repair once (2 stages): 45.0% on Verified.
  - SWE-agent-LM-32B: 40.2%, about 25 steps on solved issues.
  - SWE-Dev-32B: 34.0% at 30 rounds, 36.6% at 75.
  - SWE-Gym-32B: 20.6% at about 29 calls.

  These models were trained, though; Gemma is not.
- **Localization funnel:** file → symbol skeleton → line range, with cheap recall outside the LLM (grep/BM25/AST) and the LLM choosing among candidates. Full files hurt small-model rankers. CoSIL (graph + iterative search) took Qwen-32B function Top-3 from 46 to 61%, with a controlled +3.2-point resolve gain.
- **SWE-agent-LM-32B failures match ours:** 53% of failures hit a limit, often before any source edit, stuck localizing or reproducing. Nagging about repeated actions didn't help, so use a hard phase transition: edit by a deadline, then explore only after a failed validation.
- **Context:** append-only ReAct gets worse with longer runs. Fresh per-stage contexts and structured artifacts beat summarizing a long transcript. This supports our two-phase design.
- **Candidates:** 2-4 independent patches selected by tests (reproduction plus focused tests) beat a single patch and beat random choice (CodeMonkeys: 45.8% random → 53.0% with test voting). 120 patches doesn't fit our cap.
- **Suggested design:** deterministic recall → 1 file rank → 1 symbol/range rank → immediate search/replace patch → execute → at most 2 alternate patches or refinements → select by tests → submit, about 5-8 LLM calls normally.

Mapping to our scorer constraints (r11 §6): nothing runs before the model's first turn and there are no custom tools, so deterministic recall has to be one run_command call (a long grep/AST one-liner) or a skill (skills may score 0.00 on the scorer). Stages can be SequentialAgent sub-agents with fresh contexts (v2-2phase is a 2-stage version). Multiple candidate patches have to be done serially in one workspace (git stash / apply), each costing calls and time.
