# R2 transport failure and CPU correction — 2026-10-05

**Efficacy verdict: INSUFFICIENT_EVIDENCE.** The frozen launcher records
`INCONCLUSIVE_INFRASTRUCTURE`; preserve that raw label. The failure supplies no
candidate win, valid task failure or reason to promote/reject its mechanism.

The user's October 5 go-ahead authorized proceeding with the next prepared probe.
The fresh handoff matched, frozen preflight passed, and observed GPU free memory
was 23,202 MiB against the 21,500 MiB guard. Exact authorization and preflight
receipts are in `artifacts/replay-resume-2026-10-05/`. No other workload was stopped.

## Observed attempt

- Study: `experiments/replay-adherence-2026-10-03-r2`.
- Command: `.\.venv-kaggle\Scripts\python.exe -u experiments/replay-adherence-2026-10-03-r2/launch.py --execute --gpu-ready-authorized`.
- Model server loaded; the first scheduled B00 transport request failed during
  `/apply-template`, before the generation endpoint was called.
- One attempted transport request; **zero forwarded generation requests, zero
  completion tokens**, zero repository-task runs. All accounting is complete.
- No complete pair or panel. Eleven remaining first-panel requests and all
  twelve conditional repeat requests are unrun. No automatic retry occurred.
- Owned phase timing: setup 15.248 s; request phase 0.028 s; cleanup 2.098 s;
  total 17.383 s. The external preflight took 21.084 s. The launch command also
  repeats preflight before those owned-phase timings; do not treat 17.383 s as
  all orientation/preflight/diagnosis wall time.
- The owned server and launcher PIDs are gone; ports 18031/18032 have no listener.
  `artifacts/replay-resume-2026-10-05/cleanup.json` records the check.

The launcher exits zero after writing its outcome even on infrastructure error;
read `results.json` and capture metadata rather than interpreting process exit
alone as success. The result/capture hashes and invariant checks are in
`adjudication.json`. All 91 protected files, 137 prior artifacts and 36 sealed
inputs were rechecked unchanged. B00 and candidate archives, requests, thresholds,
sampling and schedule were not modified.

## Diagnosis and narrow proposed correction

The preserved native error is:
`Failed to parse messages: [json.exception.type_error.302] type must be string, but is null`.
`runs/capture/0001-meta.json` records `phase: prefix` and
`generation_forwarded: false`; captured bytes match the frozen B00 request.

The pinned source at
`official/local-compat-bundle/e03i-live-key-source/common/chat.cpp:453` assigns
any present `reasoning_content` directly into a string. Its `content` handling
explicitly permits null. All twelve exported request bodies have null reasoning
fields. The CPU exporter passed its compilation and fake-provider checks, but
those checks never exercised the native message parser on these frozen histories.

`normalize.py` proposes one wire correction: omit a message's
`reasoning_content` only when its value is null. Preserve null content, real
reasoning text, tool arguments/results and every other request field. The twelve
proposed bodies in `requests-proposed/` retain their original baseline/candidate
instruction difference and are **not installed in the frozen study**.

## CPU evidence and limits

`parser-canary.cpp` extracts the exact parser function from the pinned source,
uses its unchanged `common_json` implementation, and supplies minimal data-only
message structs. It links the existing ggml-base library but loads no model,
starts no server and issues no network requests. Source hashes, extracted-function
hash and the upstream MIT notice are retained in `plan.json`/`LLAMA-LICENSE.txt`.
The existing Microsoft compiler built it successfully; no tools were installed.
`build-original.cmd` preserves the executed build command. The current `build.cmd`
uses its own directory and refuses an existing executable for safe reproduction.

`cpu-receipt.json` records **26 expected outcomes in 0.265 s**:

- 12 original bodies rejected with the same null-to-string error;
- 12 proposed bodies parsed;
- non-null reasoning plus null content parsed unchanged;
- malformed numeric reasoning remained rejected.

The check also verifies idempotence, exact field-level differences, both-arm
comparability and unchanged original request hashes. These timings exclude the
one-time compiler invocation (approximately 4.3 s) and manual/agent diagnosis.
They demonstrate this parser contract only. They do not establish full template,
tokenizer, generation or hosted compatibility, or a general productivity gain.
False-rejection rate and candidate effectiveness remain unknown.

To reproduce CPU evidence, copy only this audit's source scripts, C++ file,
plan and license into a new directory directly under `experiments/` (omit
executables, objects, request/output directories and receipts), then run `build.cmd`
from that new directory using the already-installed Visual Studio toolchain;
then invoke that copy of `check_parser.py` using `.\.venv-kaggle\Scripts\python.exe`
from the workspace. The check refuses existing output directories to preserve
previous receipts. Do not delete results just to rerun it; use a copied dated
audit directory with fresh output destinations. No model command is included.

## Admission and next step

Rubric stays **[2, 3, 3, 3, 3] = 14/25**. Instrument diagnosis does not raise the
mechanism's direct-evidence score. Repository-task screening, disjoint validation,
qualification, upload and promotion remain unavailable under the existing rules.

The next admissible step is a separately specified replacement protocol: retain
this attempt, apply the same wire correction to both arms, pin the new request
hashes and unchanged archives, and validate full template/tokenizer transport
before generation. Keep the original complete panel, limits and conditional
repeat rules. Any subsequent GPU attempt requires its separate continuation
decision; no R3 model run or automatic retry was performed here. No candidate
prompt edit, hidden-data inspection, Docker job, upload or shared-tool change.

Rollback: the correction is inactive. Leave the frozen R2 artifacts intact and
omit `normalize.py`/the proposed request set from any future protocol if rejected.
Keep this diagnosis and the negative evidence. The shared MIT tools and Sir
consumer patch remain as delivered on October 3.
