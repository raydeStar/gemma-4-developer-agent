# Gemma overnight summary — 2026-10-07

All local model results are **TIER1-PROXY**. Single existing upload; no duplicate launch, final selection or upgrade.

**1. Kaggle.** Original B00 **56596078: 0.12**; exact-byte replicate **56895341: SubmissionStatus.PENDING**, score **not posted**.
Archive SHA-256 matched before/after upload. Terminal result is recorded as B00_REPLICATE when available; unavailable proxy calibration values remain blank.

**2. Throughput** — same three tasks × two seeds, 40 turns; solver + grader time, concurrent qualification.

| Configuration | Episodes/hour | Peak MiB |
|---|---:|---:|
| 1 slot, MTP on | 46.78 | 21961 |
| 2 slots, MTP off | 84.68 | 23944 |
| 3 slots, MTP off | 128.63 | 23892 |
| 4 slots, MTP off | 127.53 | 23891 |

Winner: **3 slot(s), MTP off**.

**3. Qualification.** QUALIFIED: 6; CONTROL_ERROR: 76; PREPARATION_ERROR: 8; NOT_RUN: 135. Four burned tasks remain excluded.

| Repository | Classifications | Eligible | Control/prep errors |
|---|---|---:|---:|
| marshmallow-code/marshmallow | QUALIFIED 4, CONTROL_ERROR 5 | 3 | 10/0 |
| pvlib/pvlib-python | CONTROL_ERROR 56, PREPARATION_ERROR 7 | 0 | 112/7 |
| pydicom/pydicom | CONTROL_ERROR 15, PREPARATION_ERROR 1, QUALIFIED 2, NOT_RUN 38 | 1 | 30/1 |
| pylint-dev/astroid | NOT_RUN 31 | 0 | 0/0 |
| pyvista/pyvista | NOT_RUN 16 | 0 | 0/0 |
| sqlfluff/sqlfluff | NOT_RUN 50 | 0 | 0/0 |

Ranked error events: INVALID_JUNIT_XML 112; MISSING_REQUIRED_TEST_IDENTITIES_UNDERLYING_CAUSE_UNRESOLVED 40; IMAGE_NOT_FOUND 7; IMAGE_PULL_TIMEOUT 1. 160 events on 84 tasks; gold/empty errors count separately.
Dominant cause **INVALID_JUNIT_XML (70.0%)**; proposed, not applied: Next batch: reproduce this diagnostic on synthetic plumbing or generic image metadata, propose the minimal repair and requalify. Underlying cause is not yet established.

**4. B00 baselines at 40 turns.**

| Seed | Resolved | Valid episodes | Errors |
|---|---:|---:|---:|
| 17 | 0 | 4 | 0 |
| 29 | 0 | 4 | 0 |

Invalid-call rate unknown (no baseline calls).
Turns 0; submitted/recovered patches 0/0; summed episode wall 682.2s; batch wall 5661.1s.
Per-task paired outcomes and incomplete tasks: [CSV](<C:/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/eval/package-a-prep-20261007T0047Z/B00-per-task-outcomes.csv>). Throughput and Batch 1 PROBE episodes are excluded.

**5. Package A.** VERIFIED in retained wheel code: automatic recovery for normal/turn/caught-timeout exits; nonempty recovered patches use the same grader. Generic uncaught exceptions can bypass recovery. Exact hosted wheel/termination behavior remains UNKNOWN. [File:line evidence and draft](<C:/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/eval/package-a-prep-20261007T0047Z/findings.md>). The minimal exception harness diff and Tier 0 specification are **draft only, neither applied nor run**; deployable B00 candidate prep is blocked on hosted contract/allowed surface.

**6. Stops/anomalies.** Batch status **STOPPED**; stages: TIER0, PARALLELISM_WITH_FALLBACKS, THROUGHPUT_FOUR_ARMS_40_TURNS.
Exact stop reason: [unaltered receipt](<C:/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/eval/package-a-prep-20261007T0047Z/exact-stop-reason.json>).
Pre-upload prediction was logged in upload intent, not calibration.csv; this later instruction was reconciled without backdating or re-upload. Prepared limits remain 40 turns, 1 minute, 10 counted tools; the latter bounds are retained local-contract limits, not newly verified hosted parity.
Frozen files unchanged: True; owned cleanup verified: True; reusable files and all prior records retained.

**Tomorrow:** First, diagnose INVALID_JUNIT_XML with synthetic plumbing evidence before proposing the next frozen batch.

**Final operator addendum — 2026-10-07T02:11:34.411613+00:00.** Exact stop: `DISK_BUDGET_CAP_10_GiB_HOST_RESERVE`; C: had 9.33 GiB free after cleanup at 02:10:26 UTC, below the 10 GiB reserve. All 18 MTP-off throughput episodes and all eight baselines timed out at one minute with zero completed turns/tools and empty patches. The higher processing rate counts failures and does not establish useful solving throughput. The collector exited normally (0); batch exit 1 records the budget stop. Kaggle remained pending at 02:06:48 UTC, so its terminal calibration result is unavailable; monitoring ends here.

**Tomorrow's first action:** Verify hosted time/tool limits and diagnose the zero-turn MTP-off timeout path before another frozen comparison, while restoring the required disk headroom.
