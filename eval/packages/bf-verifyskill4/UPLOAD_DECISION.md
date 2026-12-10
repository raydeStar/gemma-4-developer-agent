# Upload decision: bf-verifyskill4 ("v4") — APPROVED, conditional on Kaggle AI run 5

Drafted 2026-10-10 ~11:30 MDT.

**Owner approval, 2026-10-10 ~16:25 MDT (chat):** "ok agreed, lets do it. proceed with the plan, annoying but we will get there", in reply to the plan: wait for Kaggle AI run 5 (v4 vs ext-budgetfit-v5, 87 tasks) and upload v4 if it wins. Condition: v4 resolves more of run 5's tasks than ext-budgetfit-v5. Tie or loss: no upload; report to the owner. 56967114 cleared (public 0.15), so the pending slot is free. Upload path: `submit_once.py` in this folder (one call, no retries, receipt).

Earlier status: This draft supersedes `eval/packages/bf-tools36-v2/UPLOAD_DECISION.md`
as the recommended next upload.

**Before it can be uploaded:**
- 56967114 (the exact 0.18 bundle) must finish scoring, because only one submission may be pending at a time.
- The owner must explicitly approve this exploratory exception.

## Exact archive

`eval/packages/bf-verifyskill4/submission.zip`
- SHA-256 `82e878993095ae66de976812df3a4b0d6db8867bc88c228ed6af8be6de7b62b0`
- 9,965 bytes; fixed timestamps, so the zip is reproducible.

| Member | SHA-256 | Notes |
|---|---|---|
| `agent.yaml` | `d0a340b24bc5afa6b200584516621eaa7ebbaf4ed84e2eb4c5c2f0c0ff091bd3` | bf-tools36 v2 plus `skills: [skills/verify-fix]` |
| `configs/sampling.yaml` | `571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926` | Same as ext-budgetfit-v5 / bf-tools36 v2: thinking_budget 4096, include_thoughts true |
| `eval_config.yaml` | `3e89e9c6cf3f7c3620b37eba728de2d0055439d69a09aa5fa0ec7d2678297aae` | Same as bf-tools36 v2: 36 calls, 8 minutes |
| `prompts/system.md` | `90af9fc7a8cd215a1b2a170847d06f6fcde373fd5d67f098d79c1a32b777986e` | bf-tools36 v2 prompt plus the verify-fix section: edit first, write `check_issue.py`, then call the skill (at most three times) |
| `skills/verify-fix/SKILL.md` | `7fd7aff942f26b6d7387e5e17cbc1e998fd09682f3c25a19054644715548c647` | |
| `skills/verify-fix/scripts/diffcheck.py` | `8eb4b1ca27b81c9e630386226bba306003552b57a4fe28fb1b3cd7063c61dd99` | |

**What `diffcheck.py` does:**
- Runs the agent's check on the original code and on the edited code. Verdict: PASS, WEAK or FAIL.
- Runs up to 3 existing test files that mention the changed code, on both versions. Verdict: REGRESSION.
- Applies syntax and broken-check gates.

Derived from Wilmer E. Henao's Budget-Fit Single Agent V5 (Apache 2.0); credit him in any writeup.

## Evidence (all of it; no comparison is large on its own)

| Comparison | Engine | v4 | bf-tools36 v2 |
|---|---|---|---|
| Kaggle AI run 4, 87 tasks (2026-10-10) | Kaggle model proxy, reasoning passed through, FastAPI test packages installed | **34/87** | 31/87 |
| Kaggle AI run 3, 87 tasks (skill v3, no regression check) | Kaggle model proxy, before the engine fixes | 25/87 | 22/87 |
| Kaggle GPU bench runs 16 + 17 (32 tasks) | Exact hosted engine: vLLM 0.19.1, 4×L4 | 21/32 | 20/32 |
| Local fresh63 | llama.cpp, time ×1/2.5 | 21/63 | 18/63 |
| Local coinflip8 | llama.cpp | 17/24 (71%) | 19/32 (59%) |

**AI run 4 details** (`eval/kaggle-ai/run4_results_20261010.txt`):
- v4 wins fastapi_11194, 13207, 14419, 14458 and 14485.
- v4 loses fastapi_14356 and 9753.
- On tasks where neither side errored: 3 wins, 1 loss.
- Errors: 13 for v4, 16 for bf-tools36.
- By repo: FastAPI 22 vs 19; Rich 12 vs 12.
- fastapi_13207 is also a v4 win in exact-engine run 17.

**Against the 0.18 bundle (ext-budgetfit-v5):** bf-tools36 v2 led it in most comparisons.
- CoreWeave: 26 vs 21 of 76.
- Exact engine run 15: 12 vs 11 of 16.
- Kaggle AI run 2: 19 vs 18.
- Local coinflip8: 19/32 vs 14/32.
- Local dev24: 8 vs 9 (budgetfit ahead).

**Projection for v4 on the hidden set:** about 0.19–0.22, best guess about 0.20. This is a rough translation between task sets, not a measurement.

## Risks

- **Wall time:** the skill adds some. Locally v4 hit the time cap more often, but on the Kaggle AI and exact engines it had fewer errors than bf-tools36 v2.
- **Hosted sandbox behavior is untested.** The skill runs `python3` scripts via `run_skill_script` in the Container A sandbox, and so far only the subprocess sandbox (Kaggle) and local Docker have been exercised.
- **Rich shows no gain** (neutral).

## Gates missing (PROMOTION_POLICY.md)

- No frozen paired screen with an exact repeat against the retained baseline.
- No predeclared disjoint validation cohort.
- `promotion_gate.py` has not reported READY.

This is an exploratory exception like 56967114.

## Cost and learning question

The cost is one submission slot after 56967114 clears. The question: does the verify-fix skill (v4) beat the exact
0.18 bundle on the hosted scorer, and does it carry its consistent small lead (+1 to +3 per comparison) into the hidden
set? The answer only means something when read against 56967114's own score from the same period.
