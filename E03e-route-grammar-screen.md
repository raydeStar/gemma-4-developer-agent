# E03e: token-exact route qualification and grammar ablation

Predeclared revision 1. Diagnostic only; no agent candidate or task-score claim.
Hypothesis: the generated Gemma tool grammar sustains the malformed-key loop.
One intervention: clear only `grammar` in the native continuation request.
Retain trigger/lazy settings, preserved tokens, generation prompt, all sampling
settings, stop rules, 2,048-token cap, model, MTP-on and captured history/schema.

Pinned-source reconnaissance found that the Gemma parser constructs a tool
grammar but does not enforce parameter schemas; dictionary keys permit anything
except colon/closing brace. This is a lead, not a causal diagnosis:
[Gemma parser](https://github.com/ggml-org/llama.cpp/blob/b11146/common/parsers/gemma4.cpp).
The chat endpoint can expose its raw text, actual prompt and active settings
through `verbose: true`:
[response implementation](https://github.com/ggml-org/llama.cpp/blob/b11146/tools/server/server-task.cpp).
Native token-array input avoids newline rewriting and automatic BOS ambiguity:
[pinned API contract](https://github.com/ggml-org/llama.cpp/blob/b11146/tools/server/README.md#post-completion-given-a-prompt-it-returns-the-predicted-completion).

Freeze request 0018 from E03b, runtime/model/draft hashes, code/dependency/plan
hashes before launch. Do not read holdout, task references or execute generated
tools. First replay captured chat at seed 17 with verbose/raw token reporting
and cache disabled (common to every generation here). Require reproduction of
the invalid envelope at the cap. Tokenize `/apply-template` with BOS enabled
and tokenize the actual verbose prompt without adding BOS; require identical
token arrays and the reported prompt-token count. No saved log text is used.
Verify preserved-token IDs against the pinned five Gemma marker strings.

Schedule: chat qualification seed17; native grammar-on17; native grammar-off17;
native grammar-off29; native grammar-on29; exact chat qualification repeat17.
Require native-on17 raw text AND token IDs identical to chat17 before running
the remaining comparisons. For every native result require actual prompt parity,
identical non-parser generation settings (apart from seed/grammar as declared),
and unchanged cap/preserved tokens/speculative type. Otherwise stop as
route/contract INCONCLUSIVE, not as an ablation result. The final chat17 repeat
tests reproducibility after the intervening requests.

Metrics: cap hits, raw closure, conservative offline argument syntax/declaration
checks, server envelope validity where available, exact route/repeat parity,
tokens/time/VRAM. Offline parsing only accepts identifier keys and Gemma string
delimiters, complete tool blocks, declared fields and scalar types; it is a
diagnostic subset, NOT the server parser or a prospective ADK transport test.
Never execute or repair a generated call. Retain full outputs for review.

If both unconstrained continuations close with valid declared calls while both
constrained controls fail, and route/repeat gates hold, this supports a separate
prospective local transport candidate. Otherwise reject grammar removal as a
sufficient rescue on this prefix; mixed/no-call results are inconclusive for
validity. No production promotion regardless of outcome. No latency-gain claim
from this diagnostic. One prefix is not a general model or hosted-CT conclusion.

Six generations maximum, 12,288 generated tokens maximum, estimated 3-5 minutes
plus artifact hashing; startup <=120s, each response <=120s, owned server hard
watchdog 600s. Port8001 must be free and free VRAM >=21,500MiB. Stop only our
server on every exit. Preserve baseline/frozen code/plans, other GPU/Docker jobs,
official harness and previous evidence. No upload, training or hosted spend.
