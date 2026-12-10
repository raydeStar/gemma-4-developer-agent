# Fixture correction before r3

The complete r2 receipts and their synthetic logs are retained. Two fixture
defects prevented measuring the intended file/trace contracts: SessionTrace
exposes `entries`, not `events`, and official read_file uses the sandbox
manager's `copy_from`, which the fake omitted. Consequently r2 trace-dependent
FAILs are fixture observations, not product defects. Normal submit and exception
capture observations were available independently and are retained as well.

Supply copy_from with the predeclared three-line synthetic toy text. Capture
actual trace entries. Decode trace tool-result JSON when comparing file content;
escaped JSON whitespace is not the product contract. Keep all desired behaviors,
case inputs, upstream package bytes and budget limits unchanged. Record fake
model requests to show what continuation sees; use unique r3 log directories.
No upstream edits, inference, real command execution, task consumption or
threshold changes. Preserve r2 probe bytes in probe-r2.py and write new receipts.
