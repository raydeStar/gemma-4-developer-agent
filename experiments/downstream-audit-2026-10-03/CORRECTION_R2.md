# Parser correction before revision 2

The original audit.json, timeline.jsonl, failure-stage-matrix.csv and exact
audit-r1.py bytes are retained. Review found that CommandError observations
store stdout/stderr/exit_code inside details, while TimeoutExceeded omits an
exit code. R2 retains these nested facts and recognizes the explicit timeout
error type. Inputs, outcomes and admission thresholds remain unchanged.

Five comparison trace-counter sums exceed native result counters by one. Do
not normalize this away: preserve both numbers and their disagreement, and
continue to mark physical usage/summary completeness UNKNOWN. The correction
does not reinterpret those counters as physical requests.

Add synthetic controls for nested errors, explicit timeout and counter mismatch.
Write new suffixed receipts only; no historical commands, inference or tasks.
