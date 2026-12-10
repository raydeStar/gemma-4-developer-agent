# Runtime qualification — 25 September 2026

**Verdict: local transport and one-task verifier qualified; practical four-minute agent feasibility failed.** The approved prefetch/eager profile loads the exact model at 32K and completes the tool-call round trip, but the neutral smoke times out before its first model response completes. No tools or patch result. This is not evidence of a semantic coding failure, and no improvement claim is made. All trial servers and task containers are stopped.

## Docker and verifier

After the user enabled integration, Ubuntu-22.04 reached Docker Desktop 4.90.0 / Engine 29.7.2 and saw the exact prepared sandbox image:

```text
sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6
```

Frozen smoke task: `rich_3894`. Official swegemma 0.2.7, fresh separate verification containers, 60-second command timeout, unchanged original image and task revision.

| Control | Strict result | Actual tests | Duration |
|---|---|---|---:|
| Unchanged repository | Unresolved, exit 1 | 1 failed, 41 passed, 4 skipped | 5.108 s |
| Supplied reference patch | Resolved, exit 0 | 42 passed, 4 skipped | 4.414 s |

The negative-control log contains an assertion failure and no import/collection error. The reference patch was used only by the clean evaluator, never as agent input. This qualifies this one public verifier case; it does not prove all repositories or private hosted parity.

Receipts: `runs/verifier-controls-20260925T165644996855Z/`. Reference-derived artifacts remain private and ignored by Git. Helper: `official/probes/verifier_controls.py`.

## Observed model-startup failures

Both trials kept the original checkpoint, vLLM 0.19.1, Transformers 5.13.1, approved xgrammar 0.2.8, 32,768 context, one active sequence, 0.90 GPU utilization target and 8 GiB CPU offload. Neither reached an HTTP-ready endpoint; both ended automatically and their process groups were cleaned up.

| Trial | Delta | Outcome | Total trial time |
|---|---|---|---:|
| `capacity-20260925T165334933066Z` | Original launch recipe | PyTorch Dynamo cannot trace `OrderedDict._metadata` assignment inside CPU-offload `module.state_dict()` | 127.475 s |
| `capacity-20260925T165837622791Z` | Add only `--enforce-eager` | Compiler failure avoided; vLLM rejects input-batch reinitialization while UVA/legacy CPU offload is enabled | 121.399 s |

The second failure is an explicit guard in `GPUModelRunner.may_reinitialize_input_batch`, not an out-of-memory exception. **Do not delete/bypass it.** The guard links to [upstream quantization/offload correctness investigation](https://github.com/vllm-project/vllm/pull/18298). The loaded source also shows that heterogeneous cache groups or changed block sizes can require reinitialization. Gemma's mixed sliding/full-attention cache layout is relevant; lowering context alone is not an established fix.

Both trials loaded the checkpoint and logged 11.52 GiB for model loading, with approximately 8.02 GiB of parameters offloaded. That is vLLM's loading measurement, not total process VRAM or a successful serving footprint. Startup-only, whole-GPU sampled peaks were 17,286 MiB and 17,173 MiB respectively, including desktop/other use. Sampling every roughly three seconds can miss peaks. The second trial profiled 9.3 GiB available KV memory before the input-batch assertion. No tokens/second or inference correctness result exists from these two attempts.

The loader used Marlin W4A16 kernels and Triton attention. vLLM detected WSL and disabled pinned memory. The initial `image: 0` limit did not disable video profiling; logs still show one video item during warmup. No claim that the entire vision path was omitted is warranted.

## User-approved local prefetch candidate

The same supplied release exposes a separate prefetch offload backend. Before another GPU attempt, a CPU-only probe of its `ParamInfo.num_bytes` found:

- Float32 2×2 tensor metadata: correctly reports 16 bytes.
- Int32 2×2 tensor metadata: raises `TypeError` because it calls `torch.finfo` for an integer dtype.
- The checkpoint header contains 410 `I32` packed-weight tensors, making integer accounting relevant.

Evidence: `official/setup/prefetch-static-probe.json`; helper: `official/probes/probe_prefetch_metadata.py`. This is a direct helper reproduction, not a full unpatched prefetch model launch.

The user approved a process-local fix on 25 September. `official/probes/prefetch_compat_launcher.py` changes only that byte-count property to `product(shape) * CPU_scalar.element_size()`. Six CPU dtype checks pass: float32, float16, bfloat16, int32, int64 and uint8. It changes no tensor values, numerical kernel, attention rule, model weight, evaluator, or safety assertion. Installed vLLM files and the official wheel remain untouched. The wrapper is re-imported by spawned engine workers; startup logs confirm application in both API and engine processes.

The unmodified installed `prefetch.py` SHA-256 before the run is `b1d9db45fc150d9ea172264e6fb9a533a4b0460b1be596cba6d8a42c4c2ad7f7`.

Candidate `4090-32k-prefetch1of2-eager-bytefix-v3` retains eager execution, but replaces the legacy 8 GiB offload mechanism with explicit prefetch of one layer in each group of two (`--cpu-offload-gb 0 --offload-backend prefetch --offload-group-size 2 --offload-num-in-group 1 --offload-prefetch-step 1`). This is a **different local serving profile**, not a timing-equivalent hosted configuration or an exact A/B capability result.

Receipts: `runs/capacity-20260925T170535978358Z/`. Each trial preserves its launch command, profile, configuration hashes, source wrapper snapshot, server log, startup GPU samples and final receipt. Startup is capped at 600 seconds; at most two endpoint requests use 180-second deadlines each. Only after endpoint qualification may the third trial attempt the frozen smoke issue (four-minute agent budget, 60 tools, 40 turns, 60-second shell commands, 450-second outer watchdog). Any failure stops the sequence; no automatic parameter search occurs.

No training, broad benchmark, competition upload or cloud purchase is part of this qualification.

## Final prefetch and smoke result

The third trial reached HTTP readiness in **115.230 seconds**. The server exposed the exact permitted model alias. The wrapper was confirmed in both API and engine processes; prefetch initialized 30 modules, logged 8.4550 GB saved and a 0.3809 GB staging buffer. Model loading logged 11.66 GiB; available KV cache was 9.45 GiB. These are component-specific measurements, not interchangeable total-VRAM claims.

| Endpoint check | Outcome | Prompt / completion tokens | Request wall time |
|---|---|---|---:|
| Request a `run_command` call | Correct parsed name and exact `printf harness-ok` argument | 87 / 18 | 18.368 s |
| Supply synthetic tool result | Returns `harness-ok`, with no further tool call | 140 / 9 | 7.539 s |

No generated shell command was executed in this endpoint check. The first finish reason was `tool_calls`; the second was `stop`. Request wall time includes prefill and transport and must not be reported as pure decode latency.

The subsequent **single** official-CLI smoke on `rich_3894` retained the staged neutral agent (thinking enabled), 32K context, four-minute session cap, 60-tool/40-turn caps, and a 60-second shell-command limit:

```text
resolved: false
error: Agent exceeded session timeout (4.0 min)
duration_seconds: 245.31
agent_patch_size: 0
tool_calls: 0
test_exit_code: -1
```

The log reports no explicit `submit_patch` and no working-tree modifications. There was therefore no agent-generated patch to verify; `test_exit_code=-1` is not an observed behavioral test failure. The separate reference/unchanged verifier qualification remains valid.

The result serializer reports `total_llm_calls=0`, and the trace's token metrics are zero. **Do not interpret those as no inference or no tokens spent.** The server logs show the in-flight first agent request generating throughout the session; it was interrupted by the session timeout before a completed response/usage event was recorded. The saved trace has only the two initial prompt steps, so it cannot support a diagnosis of the unfinished reasoning content or bug-localization quality.

Recent ten-second server windows show roughly **1–1.4 generated tokens/second**. This is an observed local feasibility signal, not a controlled throughput benchmark: other Docker jobs appeared during the run, and no numerical comparison against a no-offload reference server was performed. The synthetic requests disable thinking; the neutral smoke enables it. The distinction is deliberate and recorded, not a claim that passing the tiny endpoint check predicts task performance.

Third-trial total wall time was **390.720 seconds**, including startup, endpoint probes, smoke, and shutdown. Startup-only sampled whole-GPU peak was **23,691 MiB**. A separate during-smoke observation reached 23,778 MiB, but continuous smoke-phase peak telemetry was not recorded. Host RAM peak, pure decode benchmark and completed-task token usage remain unavailable.

The post-run check confirms no listener on port 8000, neither server PID present, no running `swebench-sandbox:recon` container, and whole-GPU memory back near 1 GiB. Installed `prefetch.py` still has its original SHA-256. Evidence: `runs/capacity-20260925T170535978358Z/receipt.json`, `post-run-check.json`, `response-1.json`, `response-2.json`, `server.log`, and `smoke/` results/logs/trace.

## What this justifies next

Do **not** begin the 24-task screen or train an adapter from this CT result. After this report, the user explicitly authorized a same-architecture quantized stand-in and set a 50 generated-token/s target. `SPEED_QUALIFICATION.md` records Google's 31B QAT Q4_0 GGUF, a pinned native CUDA backend, and a matching QAT assistant reaching 95–111 decode tokens/s on three short natural coding continuations at 32K configured context. Tool envelopes pass, but exact output-token parity with no-assistant decoding fails. This is a fast local profile, **not a rescue of the official-checkpoint smoke result above**. A larger GPU for the exact CT checkpoint remains a separate spending decision. Do not lengthen task budgets silently and then compare them to this run or hosted timing.

The current outcome supports infrastructure qualification and rejects this configuration as a useful four-minute local baseline. It says nothing decisive about Gemma's ability to repair the task with adequate serving speed.

**Later, separate GGUF smoke:** `GGUF_SMOKE_QUALIFICATION.md` now records a successful unchanged-agent attempt on the same task and four-minute budget: 173.12 seconds, explicit patch submission, 42 tests passed and four skipped in the clean verifier. This qualifies local routing/tools/verification on one public task. It also exposes a long repetitive response and a backend min-p divergence; it does not establish numerical equivalence, general accuracy or hosted timing parity. The original CT result above is retained unchanged.
