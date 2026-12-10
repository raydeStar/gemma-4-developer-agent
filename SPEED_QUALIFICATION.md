# Local speed target: 50 generated tokens/second

**Outcome: speed target exceeded; behavioral equivalence not established.** The same Google 31B QAT Q4_0 main model with its matching locally converted QAT assistant measured **94.86–111.23 decode tokens/second** on three short natural coding prompts. Both tool envelopes passed. The frozen exact-output token comparison failed, so retain this as a **provisional fast local stand-in**, not a numerically equivalent control or qualified competition baseline. All trial servers are stopped.

**Subsequent harness qualification:** the user authorized proceeding without more speed tuning. The unchanged neutral agent resolved `rich_3894` in 173.12 seconds, with 42 tests passing and four skipped in the clean official verifier. Real WSL routing and tools are now demonstrated. A 16,384-token repetitive response consumed most generation before the organizer's nudge recovered submission; inherited backend min-p 0.05 is also recorded. See `GGUF_SMOKE_QUALIFICATION.md`. This one-task pass does not remove the numerical-equivalence limit below.

User-authorized on 25 September 2026: use a same-architecture quantized model for local testing. Interpret the target as **50 decode tokens/second for one active sequence**, not prompt processing or aggregate batching throughput. Preserve the earlier 32,768-token configured context. A short-prompt measurement does not establish full-context performance.

## Frozen first candidate

- Model: Google `gemma-4-31B-it-qat-q4_0-gguf`, revision `59dde24573e7e61570dba08b18a2e1fe246955ed`.
- File: `gemma-4-31B_q4_0-it.gguf`, 17,651,001,568 bytes; SHA-256 `179cfb99212709597eae5929112cfca677e1bbf566178b479ae1da0c4772874b`.
- Backend: upstream llama.cpp `b11146`, the nightly pinned by stable `v0.5.0`, Windows x64 CUDA 12.4. Both runtime archives verified against the GitHub release SHA-256 digests.
- Same 31B dense Gemma 4 QAT lineage; no fine-tune, adapter, distillation or 26B A4B architecture substitution. Text-only: no vision projector downloaded.
- All model layers on RTX 4090, 32K context, one slot, flash attention, F16 KV cache, batch 1024 / microbatch 256, eight host threads. No automatic fitting to smaller context or CPU offload.
- Separate explicit endpoint alias `local-gemma4-31b-qat-q4_0-standin`, loopback port 8001. Original CT checkpoint, vLLM environment and LM Studio installation/models stay unchanged.

Google's [model card](https://huggingface.co/google/gemma-4-31B-it-qat-q4_0-gguf) lists GGUF Q4_0 and compressed-tensors W4A16 as supported QAT formats. The matching architecture/lineage makes this a useful **local test stand-in**, not proof of numerical equivalence or unchanged reasoning/tool reliability. Backend, serialization, kernels, template and quantization differences are confounded relative to the previous vLLM run. Capability conclusions must eventually be checked on the official competition checkpoint/runtime.

## Bounded test and acceptance

1. Confirm sufficient free VRAM and idle model services; preserve desktop and unrelated Docker jobs. This is an ambient-load workstation measurement, not an exclusive-host laboratory result.
2. Start the server, at most 600 seconds. Assert startup logs report all 61 layers on GPU.
3. Check a parsed `run_command` request and synthetic tool result. Do not execute generated commands. Thinking off for this small transport check.
4. Warm up separately at 128 and 4,096 prompt tokens. Then three repeats at each length, 256 generated tokens, temperature zero, seed 42, no prompt-cache reuse. Use a frozen synthetic Python prompt, chat-template then truncate token IDs to exact lengths. Force length with `ignore_eos`; output is not a semantic-quality score.
5. Report per-request backend decode timing, prefill timing, wall time and median/range at each length. Target passes only if both medians reach 50. Tool envelope success is a separate gate.
6. Record whole-GPU samples every two seconds; sampled peaks can miss spikes and include other applications. Hard server watchdog 1,200 seconds, 180 seconds per request. Stop own server after success or failure and verify listener cleanup.

No large benchmark, training, submission, cloud spending or changed task-time budget. No strict coding-task win may be inferred from a speed or transport result.

## Reproduction

From this workspace in PowerShell:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\setup_gguf_standin.py
.venv-kaggle\Scripts\python.exe official\probes\gguf_speed_trial.py
```

Acquisition pins and verifies the official model and upstream binary archives. It refuses a leftover partial download rather than silently overwriting it. Assets/provenance are ignored under `official/gguf-standin/`; run receipts, exact commands, script snapshot, requests, responses and telemetry are ignored under `runs/gguf-speed-*/`.

## Result

The first measured candidate completed all six timed requests and both tool envelopes: median **40.50 tok/s at 128 prompt tokens** and **38.18 tok/s at 4,096**, below the target. Receipt: `runs/gguf-speed-20260925T173105994585Z/`. An earlier launch reached readiness but the runner stopped before inference because default logging omitted the required GPU-layer proof; the measured retry added trace-level logging, with no model/compute-setting change.

### Bounded follow-up, declared before execution

Change only `--backend-sampling` to move supported sampling work onto the CUDA backend. This is an experimental upstream option, not a proven improvement. Repeat the same two tool envelopes and six timed requests, with the identical model/context/cache precision/threads. Compare generated token IDs against the first run at temperature zero as a small numerical-behavior guard. This does not prove equivalence on arbitrary prompts or nonzero sampling temperatures. Stop and report if the target is not reached; do not claim a smaller model or weakened prompt as a speed win.

Outcome: **40.92 / 38.51 tok/s** medians, about 1% above the first run, all six generated token-ID sequences identical. Tool checks pass, but the log disables backend sampling for their grammar. This option is not promoted: no meaningful gain toward 50, and no evidence from repeated interleaved controls that the small difference is causal. Receipt: `runs/gguf-speed-20260925T173257784845Z/`.

### Matching QAT MTP candidate, declared before execution

Google explicitly supplies a matching QAT assistant for speculative decoding. The current upstream converter and server support `Gemma4AssistantForCausalLM` / `draft-mtp`. Acquire `google/gemma-4-31B-it-qat-q4_0-unquantized-assistant` at `96d4c8ca3cb38c107a8478587878124895d1e844`, verify LFS/blob hashes, convert the BF16 QAT weights to GGUF and then Q4_0 using upstream source/binaries at `7fe450e19305b828c199d602c23a8337aaa1f03b`. Original main model remains byte-for-byte unchanged. Assistant quant is locally derived, not a Google-published GGUF. CPU conversion uses the existing Python 3.12 / Torch 2.10 environment without installing or updating anything; this differs from the converter's current Torch 2.11 requirements file. Actual conversion succeeded, not a claim of full dependency qualification.

Use a fresh host-sampling control and one candidate differing only by the matching assistant, `--spec-type draft-mtp`, three draft tokens, all draft layers on GPU. Include the original six forced-length speed requests plus three **new natural coding prompts**, each max 256 tokens with normal EOS and thinking enabled: HTTP Content-Range parser, asyncio queue accounting, stable topological sort. This checks whether acceleration extends beyond repetitive synthetic text. Prompts are frozen in the runner before either run. These truncated continuations are throughput checks, not complete coding solutions or task grades. Compare exact input and output token IDs with the fresh control, and keep tool-envelope checks. Both runs retain the same timeouts, 32K context and shutdown guarantees.

## Final paired results

Fresh control: `runs/gguf-speed-20260925T173819533650Z/`.
MTP candidate: `runs/gguf-speed-20260925T173948298433Z/`.

| Check | No assistant | Matching QAT assistant, 3 draft tokens |
|---|---:|---:|
| 128-token synthetic prompt, median of 3 | 40.58 tok/s | **102.48 tok/s** (102.41–102.68) |
| 4,096-token synthetic prompt, median of 3 | 38.27 tok/s | **115.45 tok/s** (114.59–116.27) |
| Content-Range parser prompt, one continuation | 40.45 tok/s | **94.86 tok/s** |
| Async queue prompt, one continuation | 40.72 tok/s | **111.23 tok/s** |
| Topological-sort prompt, one continuation | 40.74 tok/s | **104.32 tok/s** |
| Parsed tool-call / result request wall time | 0.688 / 0.312 s | 0.359 / 0.203 s |
| Sampled whole-GPU peak, including desktop | 22,659 MiB | 23,048 MiB (~22.51 GiB) |

Decode timing is the backend's `predicted_per_second`, counting accepted output tokens, not all draft proposals or prompt tokens. Each speed continuation produced 256 actual token IDs. It excludes prefill: the MTP 4K requests took about **4.27 seconds end-to-end**, versus about **2.21 seconds of decoding**. All nine timed requests report zero prompt-cache tokens. One sequence was active. The configured context was 32,768 in both arms, but the longest measured prompt was 4,096; full-32K performance and sustained multi-turn task throughput remain unmeasured.

The MTP log confirms 61/61 main layers and 5/5 assistant layers offloaded to the GPU. It reports 171/248 accepted draft tokens for the short synthetic request, 186/205 for the 4K synthetic request, and 167/263, 180/223 and 174/238 for the three natural prompts. This is evidence that speculative decoding actually ran, not just that the flag was present. Main model tensors use 16,818.28 MiB of CUDA storage; a 1,102.50 MiB CPU-mapped embedding buffer is also reported. “All layers on GPU” does not mean zero host allocations or zero CPU participation.

### Exact-token guard did not pass

All nine requests were byte-for-byte equivalent JSON inputs between the fresh control and MTP candidate; **none of the nine full output token arrays matched exactly**. First differing zero-based token positions were 40 (short synthetic), 7 (4K synthetic), 254 (Content-Range), 235 (async queue), and 13 (topological sort). The three repeated synthetic trials reproduce their respective divergent sequences. This rules out a drop-in exact-output-equivalence claim. Different verification batch shapes/numerical execution are a plausible explanation, **not a proven diagnosis**. No assertion, sampler correctness check or main-model weight was bypassed to get the speed result.

Inspection also found that the intentionally token-truncated 4K synthetic prompt led to repetitive/odd text in both arms; the candidate's synthetic speed should not be mistaken for useful code output. The three complete, properly templated natural prompts give the more relevant 95–111 tok/s signal. Their saved 256-token outputs are coherent but unfinished reasoning, not validated implementations. The two synthetic tool checks pass in both arms. That is insufficient to establish preserved task accuracy, stochastic-sampling behavior, or harness compatibility.

**Decision:** the 50 tok/s local speed target is demonstrated on this bounded sample. Keep the plain Q4_0 profile as the simpler numerical reference and the MTP profile as an opt-in fast prototyping candidate. Before treating either as an agent baseline, run the official one-task smoke through the selected endpoint, preserve the four-minute budget, and inspect patch/tool/verifier artifacts. Transfer promising agent interventions back to the official CT checkpoint/runtime before making competition-quality claims. No new coding smoke or competition submission was performed in this speed experiment.

Final MTP run duration: 43.641 seconds, including startup, all probes and cleanup. Port 8001 is closed, no `llama-server` process remains, and sampled GPU memory returned to 1,747 MiB. Other applications/containers were not stopped. The unusual server exit code 1 is from Windows `Popen.terminate()` after successful probes, not a startup/inference failure. Earlier frozen run receipts are retained unchanged.

## Reproduce the assistant profile

The matching assistant's resulting GGUF is 349,162,176 bytes (317.93 MiB tensor payload plus metadata), SHA-256 `53c6d04fd0d2add103ec63c4122a98e0be57fbf1995038689236481805b4a970`. Acquisition and conversion provenance are under `official/gguf-standin/assistant-provenance.json` and `assistant-conversion.json`.

Acquire the pinned assistant/source from PowerShell:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\setup_qat_assistant.py
```

Convert once from Ubuntu bash (do not overwrite an existing different artifact without investigating):

```bash
cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp/official/gguf-standin/llama.cpp-7fe450e19305b828c199d602c23a8337aaa1f03b'
CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=8 HF_HUB_OFFLINE=1 \
  /home/raydestar/gemma4-recon/.venv-inference-local-compat/bin/python \
  convert_hf_to_gguf.py ../qat-assistant-hf --outtype bf16 --outfile ../qat-assistant-bf16.gguf
```

Quantize once, then run bounded checks from workspace PowerShell:

```powershell
& 'official\gguf-standin\llama-b11146-cuda12\llama-quantize.exe' `
  'official\gguf-standin\qat-assistant-bf16.gguf' `
  'official\gguf-standin\qat-assistant-q4_0.gguf' Q4_0 8

.venv-kaggle\Scripts\python.exe official\probes\gguf_speed_trial.py --natural-checks
# Use the freshly printed control directory for a new paired run.
.venv-kaggle\Scripts\python.exe official\probes\gguf_speed_trial.py `
  --mtp --natural-checks --compare-run runs\gguf-speed-20260925T173819533650Z
```

The speed helper stops its own server. It does not install a background service or reroute the official harness. The alias intentionally identifies a stand-in. A separate bounded helper now qualifies Windows-to-WSL routing and an explicit mapping to the required competition alias; use `GGUF_SMOKE_QUALIFICATION.md` for that command and its one-task result.
