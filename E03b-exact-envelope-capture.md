# E03b: exact chat-envelope capture

Predeclared scope: instrumentation qualification, harness-capability lane.
The baseline agent and runtime remain unchanged; this is not a new solve-rate
sample and does not promote the rejected output-cap configuration.

Hypothesis: a transparent local capture layer can preserve the complete
request body and server response for the observed tool-JSON failure, allowing
us to locate malformed arguments before ADK conversion. E03a bypassed that
path and does not answer this question.

Freeze the runner, proxy, plan, pinned model/server manifest, agent SHA and
task-control identity in the run manifest. This workspace has no commit yet;
file hashes provide the baseline identity, and no branch or remote mutation
is appropriate. The Sir Thaddeus skill's general experiment discipline applies;
its repository-specific release steps do not apply to this Gemma workspace.

Run CPU transport tests first: exact request and response bytes, streaming SSE,
non-200 response, and authentication rejection without forwarding. Authentication
headers are never stored. Bodies contain public development-task context and
are private local evidence, not public artifacts; do not apply body redaction
that would silently change the replay input.

Run at most one existing E01 first-pass failure task, `fastapi_14482`, using
the frozen `e1-output-cap` agent and qualified MTP-on model. Keep its original
2,048-token output cap, .2 temperature, .95 top-p, 32K context, F16 KV, and
official CLI's four-minute / 60-call / 40-turn limits. Proxy only records and
forwards unchanged payload bytes to a fixed local server; no tool, prompt,
sampling, or evaluator behavior is intentionally changed. Unlike E03a's
command-free replay, this capture step runs the existing network-disabled
development-task sandbox and its tools. No other jobs are stopped.

Use a separately labeled `E03b-capture` diagnostic run, outside campaign score
aggregation. First require the existing WSL synthetic tool round-trip to pass
through the proxy. Startup <=120s, helper <=680s, server watchdog <=900s;
stop owned processes/listeners on all exits. Port/VRAM conflicts or identity
drift stop before inference. No holdout, training, hosted model spend, or Kaggle
submission. No task retry if the failure does not reproduce.

Qualification requires complete body captures for each request and no proxy
transport error. Parse captured JSON responses (or reconstructed SSE deltas)
and apply the same `json.loads(function.arguments)` contract ADK uses. If the
server response already has malformed arguments, blame cannot be assigned to
ADK's JSON conversion. If response arguments parse but ADK fails, inspect the
client/stream assembly path. If no original failure reproduces, capture may
be qualified but the cause remains inconclusive. Any replay or agent checkpoint
requires its own frozen plan; do not tune during this capture run.
