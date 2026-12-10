# One official exploratory test — approval boundary

**Recommendation: one official score test of reproducer-fidelity-v1, rather than a new local qualification campaign. No upload has occurred. The private PROBE remains unrun and its image binding remains unresolved.** The instruction hypothesis does not require thinking measurements; the two-YAML archive supplies no private notebook image. This is a reason to separate the two decisions, not evidence that organizer scoring is healthy.

Exact candidate: `scratch/challenger-prep-20261007T1848/reproducer-fidelity-v1/submission.zip`

Archive SHA-256: **50a4eacfaf871c387dce317b13510cb41757d1d6e209be618ab384b97208c417**

Agent SHA-256: `f220c956a83ccb621734197f5a3892b3ad26eb6c43d8d95f6437fd9d984faeb5`

Evaluation SHA-256: `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`

Decision record SHA-256: `19b96a03e799a21e60deb31c822bf14f19f23fd78400a0934f99735881b88aea`

The only change is appended instruction text:

> For any reproduction you choose to write, preserve the issue-relevant triggering input and assert the expected behavior when checking the repair; a zero exit code or success message alone is insufficient.

Hypothesis: faithful triggering inputs and explicit expected-behavior checks reduce misleading successful reproductions and increase completed correct repairs. It targets a documented weakness in exposed Rich4006 traces; it does not explain grounded-repro-v1's hosted regression. Model, six tools, sampling, generation settings and all budgets remain byte/field matched to B00 (60-second command timeout,60tool calls,4minutes,40turns).

**Evidence and limits.** Original artifacts/hashes and only-instruction diff are verified. ZIP integrity, exact root members, six tools, instruction type/length and unchanged evaluation are checked. No repair result for this candidate exists. Full compilation was not attempted: Windows CPU venv lacks ADK,GenAI,Swegemma and Pydantic; no dependency installation or alternate runtime was attempted. Earlier26 Tier0 tests remain preserved and were not rerun. Static checks do not establish correct repairs.

Counterevidence: grounded was faster locally and still scored0.05 versus saved B000.12. Some late baseline repairs passed despite budget saturation. A formal test-suite pass previously accompanied a failed repair. More verification/instruction work could consume scarce turns and regress score.

**Missing normal gates:** paired candidate screen and exact repeat; disjoint validation and confirmation; target-model benefit/mechanism evidence; full V25 compilation receipt; verified setup/elapsed/task-count headroom. Normal upload eligibility is NO. This request explicitly concerns an exception under `PROMOTION_POLICY.md` → Exploratory exceptions; the normal gate/uploader is not weakened or given a force flag.

The frozen local fallback is two previously exposed, independently qualified public development tasks, Rich4006 and FastAPI14786, four attempts at seed17,45minutes including setup/verification. It is not ready for execution: current runner's batch path includes225-task qualification and a different adk_submission0.2.12 proxy binding. Do not invoke that broad batch for a four-run screen or change the active runner. Local/hosted parity is unverified. No claim that a new executor has been prepared follows.

**Proposed scope:** upload this exact archive **once** to `gemma-4-developer-agent`; no new private notebook/local GPU session, no PROBE retry, no automatic re-upload, no promotion/final-selection change. Cost: one submission slot; the user-stated hosted scoring ceiling is12hours. Expected elapsed time, setup, hidden-task count and participant quota treatment are UNKNOWN. The four-minute task budget is unchanged; no safe larger budget is claimed. Setup or generic infrastructure failure can consume the slot without yielding a score.

Fresh account metadata in `fresh-account.json`: one slot available, no nonterminal submission;56895341ERROR/unscored, generic system error, failure stage/duration UNKNOWN. GPU provider usage remains36.236seconds=0.603933minutes with no reservation. These facts must be rechecked immediately before any authorized upload.

**Execution after approval:** preserve the exact decision/approval and exclusive attempt receipt; verify archive/member hashes; recheck allowance, nonterminal state and duplicate message/archive identity; invoke the competition submission API once; preserve the returned reference or uncertain/error response. Track only that reference read-only until terminal. A polling timeout is not a reason to upload again. No action is executed by this document or its preparation script.

**Predeclared decision:** COMPLETE score above0.12 supports a public-score improvement only and earns review; retain B00/final selection until separately authorized. COMPLETE score at/below0.12 rejects advancement of this exact candidate. ERROR/unscored is an infrastructure/unknown outcome, not a repair loss; preserve it and stop. Never automatically edit or retry after any outcome. A single comparison against historical B00 provides no variance estimate, mechanism proof or private-set guarantee.

Requested owner decision: approve or decline **one exploratory exception and one official upload** of the exact archive above, accepting the listed missing gates and runtime uncertainty. This is separate from permission to retry the PROBE.
