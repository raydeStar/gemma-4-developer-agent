# E05 revision 1: qualify documented hosted context management locally

Status: planned. Lane: harness capability and hosted-parity infrastructure.

## Falsifiable hypothesis

Invoking the installed official evaluator through its Python API with the
documented hosted ADK compaction and cache configurations will prevent the
`fastapi_14482` neutral trajectory from exceeding the 32,768-token model window,
while preserving the same agent, task, tools, model, sampling, budgets, sandbox
and clean verifier.

## One mechanism

Replace only the stock `swegemma eval` CLI entrypoint with a small Python API
entrypoint that creates the same `EvalConfig` plus:

- `EventsCompactionConfig(compaction_interval=5, overlap_size=2,
  token_threshold=14336, event_retention_size=5)`
- `ContextCacheConfig(min_tokens=2048, ttl_seconds=1800,
  cache_intervals=10)`

These values come from the acquired official harness README. The model used by
ADK's default compaction summarizer remains the same frozen competition-model
alias. Summarizer calls must pass through the same private captured endpoint and
be counted separately. The adapter may classify requests and add the already
qualified verbose/token telemetry fields; it must not alter model input, repair
arguments, or apply the experimental declared-key grammar.

## Frozen control and candidate

- Archived stock-CLI control:
  `runs/gguf-bench-e04-neutral-fastapi_14482-r1-20260926t125357234400z`.
  It made 25 model generations, reproduced one invalid argument call, then its
  26th request was rejected at 33,794 prompt tokens against a 32,768-token
  context. That infrastructure failure is excluded from task-quality counts.
- Candidate: one new neutral B00 run on the same frozen public development task
  through the Python API settings above.
- Agent: `submissions/e0-neutral/agent.yaml`, SHA256
  `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`.
- Evaluation YAML and explicit runtime budgets remain SHA256
  `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`:
  four agent minutes, 60 tools, 40 turns and 60-second commands.
- Runtime/model/sandbox/verifier identities remain those pinned by E03j/E04.
  The development task is already consumed evidence; no holdout is opened.

## Acceptance and stopping rules

Pass only if all of the following hold:

1. The saved official trace contains at least one `compaction` event.
2. Every captured agent and summarizer request passes independent C-tokenizer,
   untouched-piece, forward-display and token-count checks.
3. No generation request exceeds 32,768 prompt tokens and no upstream context,
   transport or adapter error occurs.
4. The official evaluator writes exactly one terminal task result and cleanly
   performs verification when a patch exists. Resolution is recorded but is not
   required for this infrastructure qualification.
5. The receipt distinguishes agent generations from summarizer generations,
   reports all token usage and argument errors, and proves owned cleanup.
6. Source and artifact hashes remain frozen throughout the run.

Stop on the first infrastructure/contract failure. Do not silently retry or
admit E04 candidate inference. A successful cache configuration binding does not
prove provider-side cache reuse; only observed cache metadata/tokens may support
that narrower claim.

Before GPU work, compile the new modules, run focused proxy/API fixtures, then
run the containing CPU suite once. The live candidate is one neutral task under
the existing watchdogs. No Kaggle submission, training, public message, security
workflow, model download, global process stop or unrelated Docker cleanup is in
scope. A pass qualifies a separately frozen E04 revision 2 comparison; it does
not establish agent improvement or hosted score parity.
