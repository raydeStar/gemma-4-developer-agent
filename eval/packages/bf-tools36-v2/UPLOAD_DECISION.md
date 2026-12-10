# Upload decision: bf-tools36 v2 (exploratory exception) — DRAFT, not approved

Drafted 2026-10-09 ~12:20 MDT. **Not authorized.** Needs: Kaggle bench run 15 result, 56967114 (exact 0.18 bundle)
to finish scoring (one-pending-submission limit), and explicit owner approval of this exception.

## Exact archive

- `eval/packages/bf-tools36-v2/submission.zip`, SHA-256 `c5e1de127a66b6a068566347e771cc825aac2e314950f86493626e36e26aa678` (3,033 bytes)
- Members:
  - `agent.yaml` `680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4` (= ext-budgetfit-v5)
  - `configs/sampling.yaml` `571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926` (= ext-budgetfit-v5)
  - `eval_config.yaml` `3e89e9c6cf3f7c3620b37eba728de2d0055439d69a09aa5fa0ec7d2678297aae` (max_tool_calls 28 → 36)
  - `prompts/system.md` `a3902c80dc1fb44a6b0c7bde394b2ecfe998f90ad3f7360fd52797d2d5cd2d80` (budget numbers 28 → 36, "no new exploration after the 28th")
- Derived from Wilmer E. Henao's Budget-Fit Single Agent V5 (Apache 2.0); credit in any writeup.

## Evidence so far (2026-10-09)

- Mechanism: on the new runtime, hosted coin-flip passes used 24–28 of 28 calls; local bf-tools36 v2 passes used calls 29–36 in 3/8.
- Paid API breadth (OpenRouter CoreWeave, API-PROXY): 26 vs 21 over 76 valid tasks, 7 wins / 2 losses; FastAPI 18 vs 14, Rich 8 vs 7 (no Rich losses).
- Local (official template): coinflip8 8/16 vs 7/16; dev24 8/24 vs 9/24 (local is biased against call-budget changes).
- 12-hour fit: ~275 s vs ~250 s per task on the API engine (+10%); projection ~11.5 h worst-case panels, ~10 h typical.
- Pending: Kaggle bench run 15 (bf-tools36 v2 vs budgetfit, 16 tasks, concurrency 2), Kaggle AI engine run 1.

## Gates missing (PROMOTION_POLICY.md)

No frozen paired screen with exact repeat against the retained baseline, no predeclared disjoint validation cohort
(≥ 6 tasks, 2 trials, zero paired losses), no `promotion_gate.py` READY. Comparison baseline is the uploaded 0.18
bundle, not B00.

## Cost and learning question

One daily submission (after 56967114 clears). Question: does +8 tool calls (with matched prompt numbers) beat the exact
0.18 bundle on the hosted scorer? Interpretable only against 56967114's own score from the same period.
