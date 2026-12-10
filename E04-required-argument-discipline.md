# E04 revision 1: required-argument discipline

Status: planned. Lane: harness capability. This is a shippable declarative-agent
candidate, not a native-runtime modification.

## Falsifiable hypothesis

Adding one concise, general instruction to validate every tool call against its
declared schema before emission will reduce malformed or missing required
arguments and can convert the repeatedly failing public development task
`fastapi_14482` into a strict clean-verifier pass under the unchanged four-minute
budget.

## One mechanism

Keep B00's agent class, model, six tools, generation settings and evaluation
budgets unchanged. Append only this instruction:

> Before every tool call, verify that its JSON arguments include every required
> field with the correct type and a non-empty file path where one is required.
> Do not place Markdown fences or tool-call syntax inside argument values.

This is schema discipline, not argument repair: the harness and proxy must
forward the model response unchanged. No grammar override, token-cap change,
model swap, child agent, skill, test policy, hidden answer, or evaluator change
is part of the candidate.

## Frozen screen

- Baseline configuration: `submissions/e0-neutral/agent.yaml`, SHA256
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- Candidate configuration: `submissions/e04-required-args/agent.yaml`, SHA256
  `4344c047a5ba4f111057dc3d485e9fa823834fda993607805cc7c5e50f5a8954`.
  Both arms use the identical `eval_config.yaml`, SHA256
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`.
- Development task: public frozen `fastapi_14482`; its historical failures are
  already consumed development evidence and are not a holdout.
- Runtime: the existing qualified Google QAT Q4_0 GGUF plus MTP3, llama.cpp
  b11146, 32K context and unchanged sampling. The corrected E03j C-decoder gate
  and fatal latch are instrumentation only; the sampling grammar stays original
  in both arms.
- Schedule: contemporaneous B00 neutral control, E04 candidate, then an exact
  unchanged candidate repeat only if the first candidate strictly passes every
  gate. Sequential execution, no selective retry.
- Per arm: 4 agent minutes, 60 tool calls, 40 turns, 60-second command timeout;
  one task and one official clean verifier. Parent admission target is about
  twelve minutes, with existing owned-process watchdogs retained.
- Primary metric: strict `resolved=true` with verifier exit 0.
- Guardrails: zero malformed/undeclared/missing required argument calls, no
  proxy contract errors, complete transport capture, a nonempty patch, and no
  tool-channel text or scratch artifacts in patch paths.
- Promotion threshold: candidate strict-passes with all guardrails and the exact
  repeat does the same. Passing this single development task qualifies only a
  disjoint public validation experiment; it does not establish general gain.
- Rejection rule: stop without repeat if the first candidate misses strict pass,
  emits any invalid arguments, dirties patch paths, or hits an infrastructure or
  transport fault. Preserve the result; do not edit and retry under this revision.

The disjoint validation set and competition holdout remain unconsumed. No Kaggle
submission, training, public message, security workflow, full benchmark, global
process stop, or unrelated Docker cleanup is authorized by this screen.
