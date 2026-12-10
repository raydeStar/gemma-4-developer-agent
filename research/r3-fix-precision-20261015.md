# R3: fix precision for small-model SWE agents (owner research, 2026-10-15). Claude's grading.

**Sources.** The owner verified that GPT-5.6-sol and ExecCritic (2026) are real. Claude's earlier "invented" remark was wrong: those post-date Claude's knowledge, so they were unverifiable to Claude, not fabricated. The report's numbers come from varied model sizes and setups, so treat them as directional for our 31B / 36-call agent.

**Already in our bundle:**
- the check must fail on the original and pass after the edit (diffcheck WEAK/FAIL);
- nearby existing tests run before and after the edit (diffcheck REGRESSION);
- syntax-checked search/replace edits with context shown (g4edit).

**Adopted as v5i-verify** (= v5h + prompt-only changes):
1. A pre-submit diff review at the existing `g4edit --check` step (SpecRover / backward reconciliation): one-sentence summary, a check against the issue's exact names, messages, types and returns, and a "hides the symptom?" check. Targets false PASS (19 runs in the 10-15 audit).
2. A stricter check script: assert exact values or messages, not just "no error"; plus one edge-input assertion. Targets weak checks.
3. REGRESSION: read the failing test before deciding; keep the fix if the test asserts exactly the old behaviour the issue asks to change. Targets pvlib_1154-style reversion.

**Not adopted:**
- an issue-contract block (overlaps with item 1);
- AssertFlip, native-fixture tests and full mutation checks (more calls, unclear gain).
