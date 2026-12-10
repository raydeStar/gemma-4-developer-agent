# E03d: local nullable-scalar compatibility screen

Predeclared revision 1, harness capability, no production promotion.
E03b captured an invalid server `read_file` response that repeated result
metadata until the 2,048-token cap. Its two optional integer parameters have
empty types in the model-visible declaration. E03c showed that canonical
`anyOf` spelling alone leaves the declaration unchanged. This is a separate
candidate, not a post-hoc change to E03c.

Hypothesis: exposing the two optional line-number parameters as scalar integers
with `nullable: true` will restore usable tool declarations and improve JSON
validity on the captured failing request. Only project `read_file.start_line`
and `read_file.end_line` from the exact two-branch `INTEGER | NULL` source
schema to `{type: integer, nullable: true}`. Fail closed if the source shape has
additional branch constraints. Actual Python tools, their defaults, nullable
acceptance, required fields, descriptions, messages/history, model, and all
other schemas remain unchanged. This is a **Gemma/llama local translation
profile**, not a claim of canonical OpenAI JSON Schema or hosted-CT parity.

Freeze input request 0018 from E03b, plan and code hashes, and pinned MTP-on
runtime before inference. Verify with `/apply-template` that only the affected
declaration now exposes `INTEGER`. First require two synthetic endpoint
canaries to return the intended `read_file` arguments with integer and explicit
null values respectively (thinking off, temperature zero). Never execute them.

Replay the captured chat request through `/v1/chat/completions`, not raw
`/completion`. Schedule: seed 17 original / projected, then seed 29 projected /
original. Same request settings, 2,048-token cap, .2 temperature, .95 top-p,
top-k 64, thinking enabled, 32K context, F16 KV, and MTP-on in all four calls.
Only schema projection differs between arms; original seeds are unavailable,
so this is not a byte-identical replay of the original failure. Save complete
request and response bodies, tool argument parse outcomes, parameter types,
cap hits, tokens, latency and GPU memory. No sandbox commands or task verifier.

Gate: both synthetic canaries must preserve integer/null behavior, and the
projected arm must return two valid declared tool-call objects without wrong
line-number types or missing required fields. If it beats original at both
seeds, a separately frozen prospective full-task pair is warranted; no replay
result promotes the profile or claims a solve gain. A tie or mixed result is
inconclusive for validity; no repeat or further tuning in this screen.

Stop for identity drift, occupied port8001, free VRAM <21,500 MiB, template
gate or canary failure, startup >120s, response >120s, or 900-second server
watchdog. Stop only the owned server on all exits; preserve other jobs,
baseline configs, holdout, previous plans and captures. No hosted spend,
training, Kaggle upload, or official harness mutation.
