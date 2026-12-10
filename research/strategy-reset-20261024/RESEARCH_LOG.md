# Strategy reset research log — 24 October 2026

Owner request: stop experiments, assess the recent failures and mild successes, research a path past the external .22 reference toward .25, and produce a common evidence packet for independent Google, OpenAI and Anthropic reviews.

## Scope

Research and documentation only. No new model inference, GPU allocation, training, task replay, upload, candidate edits, or changes to another project's jobs. Existing jobs are not stopped by this research request. B00 and historical evidence remain unchanged. The other advisers are being contacted by the owner; this session does not dispatch them.

## Evidence reviewed so far

- `STATUS.md`, `DEV_LOOP.md`, `PROMOTION_POLICY.md`, and the machine-readable policy.
- The 21 October advisor brief and 22 October day plan, including the latter's corrections to the former.
- R11 failure taxonomy, R14 timing audit, R15 recovery research, and R19 archived verify-fix comparison.
- Prior-session memory used only to locate current local evidence; current workspace documents take precedence.

## Findings requiring explicit treatment in the assessment

- External v2 .22 is a development reference; the 22 October account readout records a .15 hosted high, with an exact budget-fit archive later scoring .12. Do not attribute .22 to our account.
- The old advisor brief overstates several conclusions: mixed-runtime baseline spread is not pure stochastic noise; same-file timeout counts are not a capability ceiling; early editing is an association; repeatedly exposed full54 is development, not fresh validation.
- R19 is still a design, not a runnable or passed candidate. It proposes eight fixed-state continuations / at most sixteen model calls, with working-patch controls.
- Live official overview checked in the rendered Kaggle page on 24 October: twelve hours includes sandbox setup and excludes patch validation; final deadline is 2 December 2026 at 23:59 UTC; a submission must use one permitted base model throughout. Skills execute inside the task sandbox and consume the shared budget.
- Ordinary web extraction returned empty Kaggle page bodies; rendered-browser inspection was used for the official overview. Literature is being checked from primary sources.

## Open research questions

1. Can explicit, valid failure evidence cause useful repair with no damage to working controls?
2. Can that evidence be obtained from public issue/repository information inside the existing budget, rather than supplied by an analyst?
3. Does the deployed mechanism activate naturally, and is its eligible opportunity large enough to matter?
4. Can any gain survive a matched-runtime paired repeat, diverse development tasks, and then reserved qualification?

## Completed research and decisions

- Live leaderboard confirms four .24 teams, followed by 36 teams at .22 in the visible rows. This is team-score metadata, not exact-archive attribution.
- Read six primary papers and three participant discussions. No portable, verified winning recipe was found in the inspected sources. Main convergence: evidence quality and useful corrective action deserve separate measurement; additional reasoning or training is not automatically beneficial.
- Checked the current v2 configuration directly and recorded its nine-tool surface. R19 uses a bounded six-tool microtask surface and must not be called an exact v2 runtime continuation.
- Created `ASSESSMENT_AND_SPRINTS.md`, `ADVISOR_BRIEF.md`, `SOURCES.md`, and `CONSENSUS.md`. The neutral brief excludes the preferred recommendation so other models can answer independently.
- Saved hashes/size/timestamps for 36 local source files, including metadata-only eligibility sources. This is a source snapshot, not a new task-eligibility certification or revalidation of the historical 191-file freeze.
- Recommendation: first resolve the existing bounded R19 action question; consider autonomous contract-evidence generation only if the resulting decision and coverage justify it; require natural activation, complete paired task outcomes, matched runtime and broad validation before promotion.
- Historical tests remain parked. No candidate is newly qualified, no consensus is fabricated, and no next-stage execution follows automatically.

No new inference, GPU allocation, training, task replay, Docker/model service, cloud job, upload, candidate edit, or protected task-content inspection occurred. No running service was stopped. Only this research directory and a short STATUS.md entry are intended session changes.
