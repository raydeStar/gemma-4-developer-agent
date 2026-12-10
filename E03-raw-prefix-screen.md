# E03a frozen raw-prefix screen (diagnostic only)

Status: completed; local MTP-off candidate rejected for now. Lane: harness capability. This is **not** the
exact tool-endpoint replay proposed in `E03-tool-call-fidelity.md`, because the
historical per-turn HTTP request bodies and responses were not retained.

Hypothesis: the local QAT MTP assistant contributes to malformed tool-channel
continuations on three saved prompts immediately preceding fatal ADK JSON errors.
The sole intervention is removal of `--model-draft`, `--spec-type`,
`--spec-draft-n-max`, and `--spec-draft-ngl`; the main model, server build,
context, KV type, template, and sampling stay fixed.

Inputs: final `rendered-prompts/*.txt` in the first-pass E01 runs for
`fastapi_14482`, `rich_4006`, and `rich_3772`; pinned speed-profile manifest;
and the saved synthetic `wsl-request-1.json` tool-envelope canary. The runner
records SHA-256 identities before launching. No holdout inputs, reference
patches, or generated commands are used.

Frozen schedule: two seeds (17, 29), three prefixes per seed. Arm order is
MTP-on / MTP-off for seed 17 and MTP-off / MTP-on for seed 29 (ABBA). Each
arm first calls the synthetic tool-envelope canary via `/v1/chat/completions`,
then the three prefixes via `/completion`, with original host sampling
(temperature .2, top-p .95, top-k 64, min-p .05) and 2,048 output-token cap.
The raw route preserves the rendered prefix but bypasses llama's chat tool
parser, so it measures only raw continuation shape and leakage. The synthetic
canary checks the real endpoint route but is not a reproduction of a failure.

Stop before inference if GPU free memory <21,500 MiB, port 8001 is occupied,
artifact hashes drift, or any canary is not a valid `run_command` JSON call.
Stop an owned server on all exits. Watchdogs: 120-second startup, 180 seconds
per response, 900 seconds per server. No task sandbox or Docker work.

Primary observation: number of raw continuations with a complete
`<|tool_call>` envelope and balanced value delimiters, per arm. Also record
tool names, channel-token leakage, output-cap hits, latency, and GPU memory.
A large off-arm advantage warrants a separately authorized exact-envelope
capture and full-task pair; no raw-only result promotes MTP-off. Equal or
ambiguous results reject the *raw-prefix* hypothesis only, not the possibility
of a server/LiteLLM parser problem. Baseline remains untouched.

## Recorded result (2026-09-26 UTC)

Receipt: `runs/e03a-raw-prefix-20260926T011845624387Z/receipt.json`.
The canary produced a valid `run_command` JSON envelope in all four server
blocks (without executing the command). All twelve historical-prefix raw
continuations were captured. The owned server exited; port 8001 was clear and
GPU usage returned to 1,727 MiB at the final check.

| Arm | Closed raw tool-call envelopes | `rich_4006` seed 17 | `rich_4006` seed 29 | Decode range |
| --- | ---: | --- | --- | ---: |
| MTP on | 6/6 | `write_file`, 399 tokens, closed | `write_file`, 390 tokens, closed | 88.2–99.9 tok/s |
| MTP off | 5/6 | `edit_file`, 2,048 tokens, unclosed | `edit_file`, 1,344 tokens, closed | 33.5–35.7 tok/s |

For `fastapi_14482` and `rich_3772`, the on/off raw continuations were
byte-identical at each seed. `rich_4006` diverged in both seeds; neither
off-arm output demonstrates a better tool envelope, and one was truncated.
The declared raw-prefix signal therefore **does not support** disabling MTP;
it suggests a speed and formatting loss in this tiny sample. No agent or
runtime configuration was promoted.

This is not a strict task outcome or an exact ADK/LiteLLM replay. The actual
historical chat request bodies, response bodies, server-parsed tool arguments,
and original seeds were not saved. Raw `/completion` bypasses the chat tool
parser, so the fatal JSON errors cannot be causally attributed from these
observations. A future high-fidelity investigation needs prospective,
redacted capture of complete `/v1/chat/completions` requests and responses
on a bounded development run before any parser-level paired replay. After
that, a separately frozen agent checkpoint can target the broader observed
failure mode: moving from reproduction to a relevant source edit and targeted
verification before the four-minute deadline.
