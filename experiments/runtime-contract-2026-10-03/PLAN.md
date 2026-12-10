# Isolated official runtime contract comparison — 2026-10-03

Status: predeclared before package comparison and synthetic execution.
Lane: harness capability / environment qualification, not an agent candidate.

Compare the archived official adk-submission 0.2.11 bridge with the official
wheelhouse version 28 bridge (0.2.12), holding B00 bytes and shared dependencies
fixed. Check whether the update changes reasoning forwarding/persistence and
whether malformed/unknown tools, patch capture and compaction/budgets have
safe, observable contracts. A synthetic provider must make zero model calls.

Acquisition is read-only: retrieve the public wheelhouse file list and only
small official Python wheels required for comparison; pin dataset version 28.
Do not install into existing environments. Use separately loaded package
profiles in fresh subprocesses. Preserve package bytes and SHA-256 identities.
Retain source deltas separately from executable fixture results. Inspection
is restricted to general public harness/library source, never task records,
reference/test patches, hidden tests or holdout.

## Predeclared fixtures and expected product behavior

1. B00 compiles to the exact model, six declared tools and generation settings.
2. Thinking enabled: request forwards `enable_thinking=true`; the input model
   is not mutated. Disabled reasoning remains disabled. A positive numeric
   thinking budget should be forwarded where supported. `include_thoughts`
   controls returned thought visibility independently of generation; failures
   of that semantic expectation must be recorded, not silently redefined.
3. Reasoning-only and reasoning-plus-tool synthetic responses preserve content,
   tool arguments and call IDs on conversion. Tool-call continuation should
   retain thought content without duplicating it or replacing visible text.
4. An undeclared tool and malformed arguments should yield a recoverable tool
   error, rather than terminate the task. Exercise the actual ADK tool path if
   dependencies allow; otherwise report the narrower boundary explicitly.
5. A synthetic previously submitted patch should survive an agent exception.
   Compare the actual general harness exception/capture path, using fully
   mocked sandbox/provider operations if feasible. No Docker calls.
6. Fake-provider compaction preserves task/session content and usable tool
   continuation. Fake tool/turn exhaustion records its terminal outcome and
   avoids excess calls. Counts and any child-budget gaps remain visible.

Every case reports PASS, FAIL, ERROR, or NOT_TESTED with an exact boundary and
source references. FAIL is a failed desired contract, not an infrastructure
error and not a Gemma task loss. An unchanged defect is not update regression.
Do not edit upstream code or B00 to make a fixture pass. Do not repeat failed
cases without recording a fixture/infrastructure correction in a new receipt.

## Scope, resource guardrails and closeout

Network is permitted only for package/metadata acquisition. Synthetic probes
must block network and subprocess tool execution, with fake model and sandbox
objects. No inference, model service, Docker/task verifier, repository task,
fresh cohort, packaging, upload, E11 or unrelated-project changes. Existing
WSL Python dependencies may be used read-only with bytecode writes disabled;
package profiles are selected in isolated child processes. New evidence stays
in this dated folder. Use only CPU, serial execution and bounded timeouts.

Deliver manifest/hashes, source delta report, per-case receipts and a readable
report. Distinguish bridge/ADK fixture evidence from vLLM inference and hosted
scorer behavior, which remain unverified. Recheck all 91 restart-protected
files at closeout. No rubric score or promotion decision is implied by this
environment study. The ledger gets a sharper pencil, not a larger denominator.
