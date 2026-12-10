# Research: making reproduction checks predict hidden-test success (owner relay, 2026-10-09 ~15:00 MDT)

Condensed from the owner's research paste (Dot/ChatGPT). Asked because bf-verifyskill v3's main failure was a
check that encoded the agent's own misreading (verify-fix PASS, hidden tests fail: fastapi_14419 in v2).

## Key findings (with the numbers the paste cites)

- **"Fails on the original" is far too weak.** Agentless: 213/300 Lite tasks got a test that reproduced the issue,
  only 94 of those also passed with the developer patch.
- **Semantic critic / execution feedback is the biggest lever** in test generation. ReProAgent: removing the feedback
  + triadic review (issue ↔ test ↔ log) drops Qwen3-Coder F→P 56.9% → 18.8% (Lite). e-Otter: removing the critic
  37.2% → 29.4%. Prefer failures that are assertion failures over other errors (Otter++: assertion > other failure >
  execution error; e-Otter: assertion-failure tests 50.4% F→P).
- **Repository-native tests beat standalone harnesses.** SWT-bench: the right test-file context nearly doubled
  success. e-Otter: modifying an existing test 40.2% F→P vs new test 36.1%. Otter copies imports/structure from the
  nearest test file.
- **Reproduction alone can hurt; reproduction + nearby existing tests helps.** PatchPilot ablation: 38.7% →
  +PoC only 37.0% → +PoC + functionality tests 41.67% → +refinement 45.33%. TestPrune: a tiny issue-relevant
  regression subset (k ≈ 10, >1000× smaller) improves repair 8–13% relative.
- **Diversity should be semantic, not sampled** (Otter++ 5 heterogeneous prompts; e-Otter++ 10 tests + 5 surrogate
  patches: GPT-4o 37.0% → 51.4%). Agentless: 42% oracle among 40 patches vs 32% selected, i.e. selection is the
  bottleneck. Expensive; not for 36 calls / 8 minutes.
- **Coverage is a tie-break, not an oracle.** Fuzzing/property tests: weak evidence at this budget.
- Sources: Agentless (2407.01489), SWT-bench (2406.12952), Otter (2502.05368), e-Otter++ (2508.06365),
  PatchPilot (2502.02747), Issue2Test (2503.16320), TestPrune (2510.18270), ReProAgent (2607.09123),
  UTBoost, PatchDiff, BLAST.

## Graded for this competition (single 31B agent, ~36 tool calls, 8 min; skill scripts can run code, not the model)

| Grade | Idea (our delivery) | Why |
|---|---|---|
| **A** | **Regression differential inside verify-fix**: the skill finds existing repo tests that reference the changed files/functions, runs them on the original and the edited code, reports tests that pass before and fail after | PatchPilot/TestPrune evidence; zero extra agent calls (same skill call); catches over-fixes that pass the agent's own check. **Can be pre-graded offline** by replaying stored local patches (known outcomes) |
| **B+** | **Failure-type gate in verify-fix**: classify the original-code failure (AssertionError vs other exception vs import/syntax/name error in the check); an import/env failure is not a reproduction | Otter++/e-Otter failure-class preference; mechanical, zero calls |
| **A−/B** | **Native-style check**: agent copies imports/setup/asserts from the nearest existing test; skill can run the check as pytest inside the tests dir so conftest fixtures work | Strong evidence (SWT-bench, Otter, e-Otter) but costs 1–2 calls and relies on the agent following an instruction (our prompts are often half-followed) |
| B− | Two independent checks (primary + different observable invariant) | Overfitting detector; +1–2 calls |
| C | Coverage tie-break | The differential verdict already proves the check reaches the edit |
| D | 3 candidate patches / 3 candidate tests; separate critic model pass | Budget (8 s/call → 36 calls ≈ the whole 8 minutes); a skill cannot call the model; generic self-review hurt earlier (36.8% vs 42.6%) |

Plan: build A + B+ into verify-fix v4 (no extra agent calls), replay stored patches offline to measure catch rate and
false alarms before any GPU/API run, then local coinflip8, then the Kaggle AI engine.
