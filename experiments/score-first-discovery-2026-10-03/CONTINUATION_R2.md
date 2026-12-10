# Bookkeeping correction before the candidate run

The first live B00 attempt is preserved exactly; there is no task retry. It
returned its submitted patch in 203.377 seconds, with 31 captured physical
requests and 16,438 completion tokens. The verifier returned 124, resolved=false,
and no infrastructure error. All capture and bounded-phase checks passed.

The pre-existing Rich 4006 verifier-control receipt classifies the unchanged
negative as a known infinite-loop timeout (124) and the reference positive as
resolved with exit 0. The unchanged schema-1 promotion gate accepts 124 as a
valid negative verifier result. No reference patch, hidden assertion, private
verifier log, or test payload is inspected to make this adjudication.

The original launcher mistakenly classified this supported outcome UNVERIFIED.
Its preflight also raised a schedule-gap error for any completed prefix followed
by more than one unrun slot. These are offline bookkeeping defects, not evidence
of task improvement or a reason to rerun B00.

Original scripts, receipt, package archive, plans, thresholds and candidate
archives remain unchanged. Version r2 copies correct only the 124 classification
and prefix traversal; an append-only adjudication links the original receipt.
The supported 124 outcome is FAIL only with complete evidence, no infrastructure
error, no lost patch and no phase overrun. Actual agent/model/tool/sandbox execution
continues through the same original task worker and pinned runtime. The first
trial's original B00 measurements are retained. Later bindings also identify the
CPU-checked r2 continuation lock. This is not an equal-limit qualification protocol.

All original launch limits and conditional decisions apply. Only time-1-2 may
run next, using the unchanged TIME archive. No strict target win stops the probe;
a strict win admits the original regression pair and then conditional full repeat.
No automatic retry, substitution, candidate edit, promotion or upload is added.

Use launch_r2.py for subsequent offline preflight and explicitly admitted slots.
Test_bookkeeping_r2.py uses synthetic receipts and temporary folders only.
