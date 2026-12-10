# E03h revision1: prospective chat envelope and installed ADK gate

Harness-capability diagnostic. Hypothesis: the unchanged E03g schema-derived
key grammar rescues the saved failure through the genuine server chat parser
and installed ADK LiteLLM response conversion, not just the raw subset audit.
No prompt/model/schema/official-harness change and no task solve claim.

The pinned source's server-common.cpp rejects custom `grammar` alongside tools.
Use an isolated experimental transport hook named `e03_tool_grammar_override`
after standard chat templating. It replaces ONLY the generated sampling grammar
while preserving the template, serialized parser, trigger/marker and chat format.
Only Gemma4, nonstreaming, auto-choice tools without a response schema qualify.
The normal custom-grammar rejection stays intact. This is NOT an upstream
supported API or production integration.

Copy the existing pinned 7fe450e19305b828c199d602c23a8337aaa1f03b source into
official/local-compat-bundle/e03h-chat-hook-source. Edit only server-common.cpp.
Compile an isolated llama-server-impl.dll with installed MSVC; no package,
CUDA, UI or other downloads, no security tooling. Build budget<=600s, four
workers. Retain all qualified binary files unchanged and replace ONLY that
DLL in an isolated runtime directory. The original exe, llama-common.dll,
llama.dll and all GPU/CPU backend DLLs stay byte-identical to the bundled runtime.
Any failed build/import or control parity is infrastructure-INCONCLUSIVE.

Freeze this plan, hook/source/build commands, DLL/runtime identities, original
captured request0018, E03f original control and E03g candidate raw control,
candidate grammar and runner/dependencies before inference. Repository is unborn
master with unrelated untracked work: no branch, commit, PR or upstream mutation.
Sir Thaddeus branch/release gates are not applicable to this Gemma workspace.

Before GPU launch qualify the installed WSL ADK response converter using valid
positive and malformed-JSON negative CPU fixtures; record package/source hashes.
Disable OTEL/LiteLLM telemetry and use no provider calls in that helper. It calls
the real installed `_model_response_to_generate_content_response(ModelResponse)`;
it never invokes tools. This isolates the previously failing conversion, not
the entire Runner/tool execution path. No reimplementation of JSON conversion.

Then render/tokenize untouched input0018 and require exact17,886 input IDs and
forward decoding against E03f. Schedule genuine /v1/chat/completions calls:
original17, candidate17, candidate29, original29, exact candidate17 repeat.
The only candidate body addition is the experimental grammar field. Keep cap
2,048, temp.2/top-p.95/top-k64, cache off, MTP3 and all original schemas/prompt.
Require original17 raw text/IDs exactly match E03f before candidate generation.
Require each candidate raw text/IDs exactly match the corresponding E03g raw
control, every exposed sampler/prompt/count gate, valid unmodified server JSON
tool_calls arguments, and matching installed ADK function-call names/arguments.
Require original envelopes still fail ADK with JSONDecodeError and candidate17
exact raw/call repeat. Dynamic chat IDs may differ, but preserve each actual ID
unchanged through the installed ADK conversion. No output repairs or fabricated
envelopes for model results. CPU fixtures are explicitly fixtures only.

Primary metric: valid actual envelope AND actual ADK converter call at both
seeds plus exact repeat, controls fail. Pass=transport-qualified diagnostic
only, eligible for a separately frozen fresh development task. Missing parity,
ADK fixture gates, unexpected control or mixed outcomes=INCONCLUSIVE. Otherwise
reject as sufficient transport rescue. No full benchmark, holdout, task tool
execution, Kaggle operation or production promotion here.

Max5 neural calls/10,240 completion tokens; startup<=120s, request<=120s, own
server watchdog600s, helper<=30s. Require>=21,500MiB free VRAM and port8001 free;
bind127.0.0.1 ephemeral auth, no UI. Stop only owned processes. Preserve all
baseline/historical scripts, named volumes and unrelated jobs. Security workflow
still requires separate explicit user approval. Save all failures and cleanup.
