# One-task fast-profile harness qualification

Declared before execution, 25 September 2026. User asked to proceed after speed qualification and defer further speed tuning.

## Frozen scope

- Exactly one official CLI agent attempt on `rich_3894`, unchanged neutral six-tool submission (`agent.yaml` SHA-256 `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`). Thinking enabled; temperature 0.2, top-p 0.95, top-k 64, max output 16,384 as previously staged. Effective backend handling must be inspected rather than assumed.
- Four-minute agent cap, 60 tool calls, 40 turns, 60-second individual shell commands, concurrency one. No longer task budget and no prompt/agent tuning.
- Same qualified Google QAT Q4_0 main model and matching locally converted QAT assistant, llama.cpp b11146 Windows CUDA 12.4, three draft tokens, host sampling, 32K context, F16 KV, eight host threads. Hash main weights, draft and executable before launch. No new speed benchmarks.
- Official harness/evaluator remain in their existing Ubuntu environment. Task bundle SHA-256 `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`; sandbox image ID `sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6`.
- Reuse already-qualified unchanged/reference controls from `runs/verifier-controls-20260925T165644996855Z/` only if exact task bundle and image IDs still match. No reference/test patch is added to model input.

## Transport and ownership

WSL currently uses NAT. A CPU-only authenticated canary succeeded from Ubuntu to Windows's `vEthernet (WSL (Hyper-V firewall))` adapter at `172.27.176.1:8001`. No firewall/network setting or restart was needed. The first canary also encountered accidental wildcard expansion in the default WSL shell; changing to `--exec` and an exact no-proxy host produced a clean second canary with no stderr.

Bind the native model service only to that owned private WSL adapter, never all interfaces/LAN. Generate a random per-run bearer token, pass it via the server process environment and Linux supervisor stdin, and do not save the token in run receipts. Expose the required official model name as an **explicit local routing alias** alongside `local-gemma4-31b-qat-q4_0-standin`. This does not relabel the actual model as an official CT checkpoint: manifests record the true model and alias mapping.

Before the agent, require two parsed tool/result envelopes through the actual WSL route and required alias; the first generates only `printf harness-ok`, with its result supplied synthetically, not executed. The agent then uses the real offline Docker tools normally.

For precise resource ownership, create a unique temporary image tag pointing to the **same original image ID**. Pass that tag to the CLI, including its clean verifier. The supervisor cleans only containers whose exact `Config.Image` matches its unique tag, then removes that temporary tag while preserving the original image. This is not an image rebuild or environment change. Other jobs remain untouched.

## Evidence and stopping rule

Save exact command/profile, model hashes, source snapshots, image/task/agent identities, endpoint envelopes, rendered model prompts, continuous two-second whole-GPU samples, official task result/log/trace, patch and clean verifier output. Startup 120 seconds; each endpoint request 90 seconds; official CLI outer watchdog 450 seconds; server hard watchdog 900 seconds. Stop the owned server and verify port/process cleanup after completion/failure. No automatic task retry or task selection based on outcomes.

Classify separately: transport/API failure, model failure to act, budget exhaustion, produced patch, explicit submission, clean-verifier result. A zero completed-call/token counter during an interrupted request is not zero model work. Passing this one public task qualifies local apparatus only: it does not establish general accuracy, stochastic decoding equivalence, official-checkpoint parity or leaderboard lift.

## Reproduction

From workspace PowerShell, with sufficient free VRAM:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\gguf_harness_smoke.py
```

The helper freezes the prior qualified speed profile, discovers the current WSL gateway, hashes assets, starts the authenticated service, runs the WSL endpoint checks and exactly one CLI task, then stops the service. Private receipts live under `runs/gguf-smoke-*/`.

## Result

**Passed the single local apparatus smoke.** Receipt: `runs/gguf-smoke-20260925T182020781393Z/`. Both authenticated WSL tool envelopes passed, followed by exactly one official CLI invocation with the unchanged neutral agent. No retry, human patch repair, prompt intervention, training, broad screen or upload was performed.

| Official task result | Value |
|---|---:|
| Task | `rich_3894` |
| Resolved / error | `true` / `null` |
| Clean verifier | **42 passed, 4 skipped**, exit 0 |
| Task duration | **173.12 seconds**, within the four-minute cap |
| Completed model calls | 11 |
| Budget-charged tool calls | 8, plus explicit `submit_patch` |
| Submitted patch | 1,125 bytes, two files |

`submit_patch` is deliberately not charged against the tool-call budget by the released harness, so nine actual tool events and the reported count of eight are consistent. The two transport probes are additional model requests, not part of the task's eleven calls. The independent clean verifier ran the real tests, not an empty collection; the unchanged/reference controls remain valid because the exact task and image identities matched.

### Patch and trace inspection

The patch adds type checks around `__qualname__` in `rich/_inspect.py`, falling back to `__name__` and then the existing name when the attribute is not a string. It also leaves a 16-line `reproduce_issue.py` in the repository. That scratch script catches exceptions without returning a failing exit status. The agent did not add a regression test or invoke pytest itself; the clean official verifier supplies the actual test evidence. This is a verified task solve, not a claim that the patch is polished for upstream review.

The agent made the code edit by about 28 seconds and reran its reproduction. That tool response contained exactly 5,000 stdout characters, cut off mid-table, with no visible final `Success` marker. The next response spent **130.74 seconds** reaching the 16,384-token output limit; it included **8,121 lines containing only `...`**. The existing organizer continuation nudge then told the agent to stop repeating and emit a tool call or submit; it submitted on the next call. No extra instruction was supplied by this experiment.

This one response consumed **86.8% of the task's 18,880 completion tokens**. The ordering supports an observed truncated-output/missing-marker event followed by repetitive reasoning, **not a causal diagnosis**. Whether MTP, sampling/backend behavior, model behavior or the tool interaction causes this failure remains unisolated. Repetitive decode speed is not useful task throughput. The next bounded investigation should target reliable interpretation of truncated tool output and prompt submission after verification, with fresh controls, rather than further token-rate tuning. Do not change the official tool implementation or infer a general improvement from this now-inspected task.

The trace records 84,409 cumulative prompt tokens, of which 74,130 are cached, and 18,880 completion tokens. These are sums across calls, not a simultaneous context size or all newly processed prompt tokens. The long response used 11,950 input plus 16,384 output tokens, within the configured 32,768 context. This extends the earlier 4K-prompt speed probes to a real multi-turn smoke; it is not a full-context throughput benchmark.

### Effective profile and cleanup

Model, assistant and executable hashes matched the speed-qualified profile. Main and assistant offload remained 61/61 and 5/5 layers. Logs confirm thinking enabled, temperature 0.2, top-k 64 and top-p 0.95. The backend additionally inherited **min-p 0.05** and repeat penalty 1.0; min-p was not specified by the neutral agent. This is a recorded local-backend sampling divergence, not official CT/vLLM parity. The earlier failed exact-token comparison also remains a qualification limit.

Startup took 16.593 seconds; full Windows-owned execution, including startup, transport probes, task and cleanup, took 211.984 seconds. Two-second whole-GPU samples peaked at 23,124 MiB including desktop use and ended at 1,693 MiB. Sampled peaks can miss spikes. The server's exit code 1 reflects intentional Windows termination after successful work, not an inference crash.

The server and WSL helper stopped, port 8001 has no listener, and the harness removed its own containers. Only this run's temporary image alias was removed; the original sandbox image and unrelated running container were preserved. No Docker/WSL restart, firewall change, environment upgrade or persistent background service was needed.

### Evidence and boundary

The run directory preserves `manifest.json`, source snapshots, command/process receipts, `wsl-preflight.json`, both request/response envelopes, rendered prompts, `server.log`, `gpu.jsonl`, and final Windows/WSL receipts. The official result is in `smoke/task_results.jsonl`; inspect `smoke/logs/rich_3894.log`, `smoke/traces/trace_rich_3894.json`, `smoke/patches/rich_3894.patch` and `smoke/test_outputs/rich_3894.log` for the behavioral evidence. These generated/private artifacts remain ignored by Git.

**Decision:** Windows-to-WSL routing, real Docker tools, explicit patch submission and clean verification are now demonstrated for the fast local profile on one public task. This is a usable prototyping apparatus, not evidence of general task accuracy, preserved stochastic decoding, competition-checkpoint parity, an agent intervention gain or a leaderboard result. The prior CT/vLLM timeout remains a separate historical result. No further inference was started after this smoke.

The later one-change output-cap diagnostic is documented separately in `OUTPUT_CAP_EXPERIMENT.md`; it does not alter this frozen baseline result.
