# E03g: schema-declared top-level argument keys

Predeclared revision1, harness-capability diagnostic. Hypothesis: restricting
top-level argument keys to each tool's declared properties prevents malformed
key continuations and restores closed usable calls on the frozen failing prefix.
One intervention: rewrite only the generated GBNF string's per-tool argument
dictionary references to new per-tool dictionaries with enumerated property
names. Keep the original generic dictionaries/values for nested data. Do not
enforce scalar types, required fields, ordering or uniqueness in this candidate;
the independent frozen raw audit still checks required/scalar contract validity.

The pinned tool grammar currently uses generic dictionaries with unrestricted
non-colon/non-brace keys:
[Gemma parser](https://github.com/ggml-org/llama.cpp/blob/b11146/common/parsers/gemma4.cpp).
Candidate property names come ONLY from the captured public request schemas,
never from answers, reference patches or task-specific locations. Handle zero-
property tools with empty dictionaries; fail closed on unqualified names, rule
shapes, rule collisions or unsupported additional-properties declarations.
Do not change server binaries, chat/parser templates, schema rendering, client,
agent prompt, model/MTP, or historical runners/plans.

First qualify the candidate grammar with the bundled b11146 C grammar sampler,
vocabulary only, zero neural inference, in a <=60s subprocess. Apply the actual
sampler's token mask to positive integer/null/empty-tool/string-content fixtures,
a nested-data syntax-preservation fixture, an equals-key prefix, undeclared
metadata and zero-arg-tool extra fields. Require original/candidate acceptance
for positives and nested syntax; require original acceptance but candidate
rejection for each negative prefix/field. The nested fixture deliberately does
not validate scalar tool types; it proves unchanged nested grammar only. These
are grammar checks, not executed tools or model quality results.

Freeze input0018 and the qualified E03f prompt IDs/settings/raw control,
runtime/model/draft/DLL hashes, candidate/code/dependency/plan hashes before
launch. Render/tokenize the untouched captured chat request; require exact E03f
ID match and forward-piece decoding. Keep 17,886 input tokens, 2,048 output cap,
seeds17/29, .2 temperature, .95 top-p, top-k64, cache off and MTP3. In each paired
native request ONLY `grammar` differs. Compare all exposed non-parser settings
and the actual displayed prompt/count on every response.

Schedule: original17, declared-keys17, declared-keys29, original29, exact
declared-keys17 repeat. Original17 must match the archived qualified E03f raw
text AND generated tokens exactly before candidate generation. The candidate
repeat must match its first seed17 raw text/tokens exactly; failed infrastructure,
canary, input/control/settings or repeat gates mean INCONCLUSIVE, not a win.

Metrics: conservative raw declared-call validity, closure, cap hits, exact
repeat/control parity, tokens/time and sampled GPU usage. Keep the E03e raw
parser unchanged; do not repair outputs. If candidate is valid at both seeds
and its exact repeat, while controls fail, retain it only as a diagnostic lead
for a separately frozen prospective chat-envelope/ADK test. Otherwise reject
it as a sufficient rescue; mixed/no-call outcomes are inconclusive. No production
promotion, task-solve or general hosted parity claim. Holdout stays sealed.

Budget: five generations max, 10,240 completion tokens max; expected<=4 minutes
plus hashing. CPU canaries<=60s; startup<=120s; response<=120s; server watchdog600s.
Require free VRAM>=21,500MiB and free port8001. Bind127.0.0.1 with ephemeral auth,
no web UI/server tool execution. Stop ONLY owned server/helpers on exit. Preserve
B00, official harness, artifacts and unrelated jobs. No downloads, cloud calls,
Kaggle operations, training or security tooling. Security workflows require
separate explicit user approval.
