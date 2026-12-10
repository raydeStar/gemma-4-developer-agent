# Approved official experiment — accepted, result pending

The owner approved one exploratory exception and one upload after reviewing the exact archive, missing normal qualification gates, runtime uncertainty and destination. The submission API was called once; Kaggle returned **56920172**, then independently listed the matching archive message as **PENDING**. No score is yet verified.

- Candidate: **reproducer-fidelity-v1**.
- Competition: **gemma-4-developer-agent**.
- Archive SHA-256: `50a4eacfaf871c387dce317b13510cb41757d1d6e209be618ab384b97208c417`.
- Submitted at2026-10-07 19:27:32.850UTC according to Kaggle's record.
- Exact agent SHA-256: `f220c956a83ccb621734197f5a3892b3ad26eb6c43d8d95f6437fd9d984faeb5`.
- Exact evaluation SHA-256: `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- One change: appended reproduction-fidelity/expected-behavior instruction. All other B00 settings and budgets remain matched.

The saved B00 public score remains0.12 (56596078); grounded0.05 (56627672) remains a distinct historical result. B00 replicate56895341 remainsERROR/unscored with unknown failure stage. No contemporaneous baseline replicate, candidate repair screen, repeated screen or disjoint validation ran for this experiment. Full V25 compilation was not run. Those gaps were explicitly included in the approved exception.

`owner-approval.json` records the exact authorized archive/decision and scope. `upload-attempt.json` is the exclusive one-attempt intent; `upload-receipt.json` records the accepted reference and independently matching row. `observations/` contains append-only read-only metadata observations for this reference alone. Public-score/status metadata is permitted evidence; no hidden tests, patches, scorer task logs or private session transcripts were inspected.

At the latest observation recorded before this report (19:36:46UTC), state wasPENDING; public score empty; notebook quota still36.236seconds=0.603933minutes with no reservation. Queue/setup/generation/validation times and actual scoring GPU hardware are UNKNOWN. Pending elapsed time is not execution time. No private notebook session or local GPU session was launched, and active local work was not inspected or interrupted.

Tracking is read-only. PENDING/RUNNING or an observation error never authorizes another upload. A terminalERROR/unscored outcome is preserved separately from repair failure and has no automatic retry. A complete score at/below0.12 rejects advancement of this exact candidate; a score above0.12 supports public-score improvement only and earns review. Neither outcome automatically changes B00, final selection or promotion status.

The private PROBE remains unrun with a separately unresolved image binding. The approved official experiment does not authorize its retry. The15-minute CPU observer is only a bounded polling window; its exit does not stop Kaggle's scoring job or declare that job terminal.
