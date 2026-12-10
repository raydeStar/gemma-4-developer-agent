# E03i revision1: live schema-derived constraints on one neutral smoke task

Harness-capability experiment. Hypothesis: applying E03g's declared top-level
argument-key grammar to each live neutral-agent request preserves strict task
completion and eliminates malformed/undeclared tool arguments on a fresh task
trajectory through the unchanged official harness. No prompt/cap/schema change.

Task is the existing frozen smoke sentinel fastapi_14786 from dev-v2, selected
by BENCHMARK_TIERS.md before this candidate, not by new output inspection. It
was historically run under B00; fresh means a new trajectory, NOT an unseen
task or accuracy sample. No holdout task execution/expected-answer inspection;
only frozen identity/disjointness metadata may be verified. No reference/test
patch reads by the optimization agent.
Re-use its qualified unchanged/reference verifier receipts and sandbox profile.
The header edge-case task is a repository benchmark, NOT a security workflow.

Neutral configuration e0-neutral SHA remains
2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765:
six standard tools, identical instruction, temp.2/top-p.95/top-k64, native
neutral16,384 output cap and thought settings. Main Google QAT Q4_0 GGUF,
QAT MTP3 draft, pinned b11146 neural/backend/parser DLLs,32K/F16 KV unchanged.
Keep ordinary sampling defaults (no newly imposed seed). Neither agent nor
official harness source is edited. Both arms use identical diagnostic capture.

Integration: preserve the E03h experimental sampling-grammar hook. In a new
isolated source/runtime copy, extend ONLY /apply-template to optionally expose
its existing generated native parameters under `e03_return_params`. This is
template-only, no extra neural generation. A fixed private adapter uses each
actual chat request's current template grammar and public tool schemas with
the unchanged E03g Python transformation. Candidate adds only the existing
e03_tool_grammar_override to generation; control has no hook field. No frozen
specimen tool grammar is reused for live requests. Reject unsupported schemas,
streaming, tool choices, preexisting hooks/grammar, mismatched actual-prefix
count or effective generated grammar; never silently fall back or repair output.
Both arms add verbose/return_tokens instrumentation, apply-template/tokenize
checks and byte-exact response capture equally. Preserve incoming/outgoing
request bytes separately, effective grammar hashes, schema fingerprints, all
responses, metadata and generated arguments. Never log auth.

Before task admission: CPU boundary/mutation/transport tests, Docker profile
and WSL route, free VRAM>=21,500MiB, free ports8001/8002, full pinned hashes.
Template-only input0018 qualification must match E03h original grammar and
untouched prompt IDs, and derived grammar must equal the E03h candidate. This
qualifies the additive render hook without re-spending raw neural replays.
Compile only an isolated server implementation DLL with existing tools, <=600s,
four workers, no downloads/UI/package changes. All other runtime binaries must
match E03h; require the same qualified main/draft GPU placement before the task.

Schedule: contemporary neutral control, declared-keys candidate, then an exact
candidate configuration/task repeat ONLY if the first candidate passes strict
verification and all transport/patch guardrails. No edits between repeats.
Exact repeat means same configuration and task, not deterministic stochastic
token output (existing neutral sampling seed is not changed). Stop on any
infrastructure/contract error. Never rerun an unfavorable result. No broad
benchmark, submission upload, training or automatic disjoint run here.

Primary metric: unchanged official strict verifier resolved=true and exit0.
Guardrails: every live model call has complete successful capture and prefix/
effective-grammar parity; arguments parse as declared object fields with required
properties and supported scalar types; no tool marker pollution in paths or
patch filenames. Candidate must not turn a control PASS into FAIL. Track tokens,
calls, cap hits, wall times, sampled2s GPU usage and patch paths independently.
One sentinel cannot establish a solve-rate gain. Passing candidate+repeat only
qualifies for a separately frozen disjoint development comparison; no production
promotion. Candidate fail or dirty argument/path/patch gate => reject this task
gate. Failed infrastructure/parity => INCONCLUSIVE, exclude from quality counts.
Timing differences are observations, not proven throughput improvements.

Budgets: at most3 task invocations, each original4 agent minutes/60 tool calls/
40 turns/60s shell timeout/450s CLI watchdog. Keep4-minute budget unchanged.
Admission wall allowance18min excluding compilation/hash preparation; do not
admit another task after12min (allow an admitted task to reach its watchdog).
Each owned server watchdog900s; startup120s. Fixed private WSL adapter binding,
ephemeral auth in memory, no UI/provider/cloud endpoints, no credential logging.
Stop only owned server/helper/process group and this run's uniquely tagged
sandbox leftovers/image alias, preserving original/compat images, volumes and
unrelated jobs. Save all failed artifacts. Baseline/ledgers/historical runners
unchanged; use new isolated run receipt instead of campaign ledger promotion.

The repository is unborn master with untracked user work; use artifact SHA
identities, no commit/branch/PR. Sir Thaddeus repo-specific delivery gates do not
apply here. No security plugin, scan or service is initiated. Such workflows
still require separate explicit user approval.
