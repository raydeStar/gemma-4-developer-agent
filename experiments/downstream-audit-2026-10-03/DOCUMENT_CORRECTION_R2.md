# Document marker correction

The first rendered REPORT.md matrix mistakenly used every successful event with
a source-path argument when displaying the last successful edit. That includes
reads. The audit parser correctly restricts edits to the edit stage; its r2
evidence, admission scores and no-go decision are unchanged.

The final REPORT-r2.md uses edit-stage events only. Synthetic controls distinguish
source reads from source edits and the last attempted edit from the last successful
edit. Rich 4077 first has a successful edit at step 31 and a budget-rejected edit
attempt at step 42. Post-last-attempt diagnostics must not be described as
post-last-successful-edit diagnostics. The report now makes that distinction.

The original REPORT.md and document-r1.py are retained. This correction changes
the document presentation only, not a candidate, task run or historical receipt.
