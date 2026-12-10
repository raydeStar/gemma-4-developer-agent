# E03c: schema translation render probe, no inference

Freeze before running: captured E03b request 0018, the matching final rendered
prompt, qualified MTP-on runtime, and `e03_schema_render_probe.py` by SHA-256.
Only call `/apply-template`, never completion or tools. No candidate is promoted.

Observed local input: `read_file`'s optional integer fields have `any_of`
containing uppercase `INTEGER` and `NULL`, plus `nullable: true`. The installed
ADK `_schema_to_dict` normalizes types in properties/items but does not recurse
into or rename `any_of`. The saved model declaration contains an empty type
for these two fields. This is distinct from the captured repeated malformed
arguments; causal linkage remains unproven.

Candidate: canonical JSON Schema spelling (`anyOf`) and lowercase nested
type names, applied only to function parameter schemas. Preserve nullable,
required, descriptions, messages/history, model, and all generation settings.
No flattening or removal of union/null semantics. Test original-render parity
and whether this semantic-preserving normalization restores the integer type
in the model-visible declaration. If it does not, stop; do not improvise a
different normalization or infer a task gain. A scalar nullable representation
would be a new, separately declared compatibility candidate.

The pinned server documents `/apply-template` as formatting without inference:
https://github.com/ggml-org/llama.cpp/blob/b11146/tools/server/README.md#post-apply-template-apply-chat-template-to-a-conversation
Standard union keyword reference:
https://json-schema.org/understanding-json-schema/reference/combining#anyof

Guardrails: preserve unrelated GPU/Docker jobs; free VRAM >=21,500 MiB;
bind localhost only, random bearer token not saved; verify pinned artifacts;
120-second startup, 30-second rendering requests, 240-second owned-server
watchdog; stop the owned server and verify listener removal on every exit.
