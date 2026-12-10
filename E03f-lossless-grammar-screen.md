# E03f: lossless-template route qualification, then grammar ablation

Predeclared revision 1, harness-capability diagnostic only. This is a new run;
preserve E03e's failed gate and code unchanged. No production promotion or task
gain claim. No security plugin, scan, upload, service or workflow is part of this
experiment. Such a workflow requires a separate explicit user approval.

Hypothesis/mechanism: removing only the generated tool grammar breaks the
metadata-key loop on captured E03b request0018. Candidate native requests differ
from their constrained controls ONLY by `grammar: ""`. Same exact input IDs,
original schemas/history, seeds17/29, temperature.2, top-p.95, top-k64,
2,048-token cap, cache disabled, stop/lazy/trigger/preserved-token settings,
generation prompt, qualified QAT Q4_0 main/draft and b11146 MTP3 runtime.

E03e demonstrated why the diagnostic prompt must not be re-tokenized. Tokenize
the untouched `/apply-template` result with special-token parsing/BOS enabled.
Before generation require those IDs to match the previously qualified offline
template-token array exactly, and `/detokenize`'s per-piece output to equal
`<bos>` plus the untouched template. Freeze the offline receipt/input IDs and
hashes alongside plan/code, captured request and pinned runtime assets.
The API concatenates token pieces; the verbose prompt instead uses cleanup:
[pinned routes](https://github.com/ggml-org/llama.cpp/blob/b11146/tools/server/server-context.cpp),
[piece decoding](https://github.com/ggml-org/llama.cpp/blob/b11146/tools/server/server-common.cpp).

Generate captured chat17 with verbose/raw tokens. Require capped invalid-call
reproduction, its reported count to equal the source-ID count, and its displayed
prompt to match the already-qualified BOS-plus-punctuation cleanup for this
fixed specimen. That display is never used as a generation input. Check the five
preserved marker IDs. Then native grammar-on17 must match chat17 raw text AND
all generated token IDs exactly, with matching prompt/count and all exposed
non-parser settings. Stop before candidate inference if any gate fails.

Schedule: chat17, native-on17, native-off17, native-off29, native-on29, exact
chat17 repeat. Native settings differ only in the declared seed/grammar. Verify
every response's exposed sampler/cap/marker/speculative settings and displayed
prompt. Final chat17 must exactly repeat its raw text/token IDs. Failed route or
repeat gates mean INCONCLUSIVE, not a causal grammar verdict; no automatic retry.

Metrics: raw-call closure, cap hits, conservative offline declared-call scalar
validity, actual server envelope validity for chat controls, exact route/repeat
parity, tokens/time/VRAM. Reuse frozen E03e syntax checks without adapting them
to outputs. They are a diagnostic subset, not the native server parser or an
ADK transport qualification. Generated tools are NEVER executed or repaired.

If both off arms close with valid declared arguments and both on arms fail,
with route/repeat gates qualified, this warrants a separately frozen prospective
transport experiment. Both off arms failing rejects grammar removal as a
sufficient rescue; mixed/no-call results are inconclusive. No production
promotion, latency-win claim, task verifier or hosted-CT extrapolation here.

Budget: <=6 generations, <=12,288 completion tokens; typically3-5 minutes plus
hashing. Startup<=120s, response<=120s, owned server watchdog600s. Port8001 free;
free VRAM>=21,500MiB. Bind127.0.0.1 with an ephemeral API key, no web UI or
server-side tool/MCP execution. Stop only our server on every exit. Preserve
other jobs, B00, frozen campaign/holdout, official harness and historical runs.
No cloud model use, downloads, security tooling, training, or Kaggle upload.
