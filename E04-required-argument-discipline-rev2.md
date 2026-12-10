# E04 revision 2: required-argument discipline with qualified compaction

Status: frozen before implementation and candidate inference. Lane: agent
instruction experiment; local stand-in qualification only.

## Falsifiable hypothesis

Adding one general instruction to verify every required tool argument before a
call can complete the frozen public development task without malformed tool
arguments or task-quality regression when both arms use the newly qualified
hosted-parity compaction path.

This revision does not claim the instruction is better merely because it
passes. The bound neutral control already passed this task. At most, two exact
candidate passes qualify the mechanism for one separately frozen disjoint task.

## One changed mechanism

The candidate changes only `instruction` in `agent.yaml` by adding:

> Before every tool call, verify that its JSON arguments include every required
> field with the correct type and a non-empty file path where one is required.
> Do not place Markdown fences or tool-call syntax inside argument values.

All tools, model alias, sampling, token budget, task, sandbox, verifier, runtime,
context settings and watchdogs remain unchanged.

## Frozen artifacts and control

- Candidate `submissions/e04-required-args/agent.yaml`: SHA256
  `4344c047a5ba4f111057dc3d485e9fa823834fda993607805cc7c5e50f5a8954`.
- Candidate and neutral `eval_config.yaml`: SHA256
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- Neutral `agent.yaml`: SHA256
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- Bound contemporaneous neutral arm:
  `runs/gguf-bench-e05-compaction-fastapi_14482-r1-20260926t131413184625z`,
  receipt SHA256
  `37c3fd8d4be83103bf2030cb81a321c98a4c3b25519907b764e422db670e8158`.
- The neutral arm's frozen offline observer audit is
  `runs/e05b-compaction-observer-audit-20260926.json`, SHA256
  `c78b8d3c54aee1b98fde9603e1f884b64579f56e44edee92ad1afaabc689c832`,
  outcome `qualified`.
- Frozen task: `fastapi_14482` from the already consumed public development
  slice. No holdout is opened.
- Context configuration is exactly E05:
  `EventsCompactionConfig(5, 2, 14336, 5)` by named fields and
  `ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10)`.

## Schedule and admission

1. Treat the bound E05 arm as neutral trial 1. Do not rerun it.
2. Run candidate trial 2 once.
3. Admit candidate trial 3 only when trial 2 has a clean terminal official
   result, strict verifier pass, non-empty clean patch, zero argument errors,
   byte-exact forward parity, no prompt above 32,768 tokens, and at least one
   raw-capture-qualified compaction cycle.

Total new inference allowance is therefore one task, plus one exact repeat only
after the predeclared gate. Each task retains four agent minutes, 60 tools, 40
turns, 60-second commands, 450-second harness watchdog and 900-second owned
server watchdog.

## Acceptance and stopping rules

The experiment qualifies for one disjoint validation task only if:

1. Candidate trials 2 and 3 both resolve `fastapi_14482` with verifier exit zero
   and no task error.
2. Both candidate captures have equal request/record/complete counts, HTTP 200,
   all five C/forward parity checks true, zero adapter/argument errors, and no
   fatal latch.
3. Both contain at least one compaction-summary request whose returned text is
   embedded byte-for-byte in the immediately following agent request under the
   ADK `[model] said: ` envelope, with a lower prompt-token count than the
   immediately preceding agent request.
4. Both patches are non-empty and contain no tool syntax, sentinel text, or
   contaminated path. Candidate source and frozen infrastructure hashes remain
   unchanged across trials.
5. Owned listeners, helper, task containers and temporary image aliases are
   gone after each run; the original and compatibility images remain; unrelated
   containers and processes are untouched.

Stop immediately on infrastructure/contract failure. A candidate failure or
dirty output rejects the candidate and suppresses the repeat. Do not silently
retry, change the prompt, switch models, repair arguments, enable declared-key
grammar, download a quant, submit to Kaggle, or run a security workflow.

Passing only means `task-qualified-for-disjoint-validation`; it is not a local
win, hosted score gain, official-checkpoint equivalence, or promotion decision.

