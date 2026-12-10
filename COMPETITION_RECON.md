# Gemma 4 Developer Agent Competition — reconnaissance

Evidence cutoff: 25 September 2026. Public-page reconnaissance was followed by authenticated acquisition of the current official bundle. Prepared for the Windows 11 / RTX 4090 workstation. This is an investigation and an experiment specification, not a performance claim.

## 1. Executive summary

This is a constrained software-repair agent competition. The submitted artifact is a declarative ADK agent package; the organizer supplies the model service, repository tasks, tools, sandboxes, and verifier. Prompts, tool selection, deterministic skill scripts, orchestration, and optional adapters are the participant's main controls. A successful configuration must produce correct patches across sequential tasks within a global time limit.

The most useful result of this reconnaissance is a set of concrete contract discrepancies:

| Finding | Evidence | Consequence |
|---|---|---|
| `search_similar_code` has no natural-language query encoder | Released retrieval source; synthetic executable probe | Start from an existing symbol. An unmatched issue description returns no results. |
| Numeric `thinking_budget` is validated but not forwarded by the released LiteLLM path | ADK conversion source plus submission bridge; executable bridge probe | A 1024-versus-4096 budget sweep may be a no-op. Verify the outgoing request before measuring it. |
| `include_thoughts: false` sets `enable_thinking=false` | Submission bridge; executable probe | This changes thinking behavior, rather than merely hiding thoughts in logs. |
| Skill execution uses the task-start timestamp; ordinary shell tools use agent-session remaining time | Runner and code-executor source | Slow setup can reduce the skill-script timeout even before an equivalent shell command would time out. |
| Public source and hosted settings are not interchangeable | Local CLI defaults versus staff clarification | Explicitly pin all four hosted budget fields and pass the same values to local CLI flags. |
| Official sample recommends keyword retrieval despite the symbol-query contract | Acquired sample prompt, README section 6.8, executable retrieval probe | Correct the query contract before interpreting a graph strategy's performance. |
| Hosted pooling/compaction differs from local CLI defaults | Acquired README versus `ContainerConfig` and `EvalConfig` | Stock local timing/context behavior is not automatically hosted parity. |
| Current graphs omit standalone async-function snippets | All 127 graphs audited; four snapshot AST samples contain 1,230 async definitions | Keep lexical/AST fallback; do not treat graph absence as source absence. |

The 4090 can support investigation and potentially an offloaded model service, but a faithful, fast 32K-context run has not been demonstrated. The model file contains 21.67 GiB of tensor payload. Actual resident memory may be lower because of tied weights and unused multimodal components, but KV cache and runtime buffers add memory. A single 48 GB CUDA GPU is the smallest configuration I would choose for a dependable first trial; this is a capacity recommendation, not a measured minimum. The official README documents 4× L4 and 32,768 tokens, which is a stronger starting point for timing parity.

**Current completion boundary:** official artifacts/source inspected; separate Linux environments installed; neutral six-tool agent compiled; official sandbox image built. The user enabled Ubuntu Docker integration. On frozen smoke task `rich_3894`, unchanged code genuinely fails one test and the supplied reference passes all 42 non-skipped tests. Two legacy CPU-offload launches fail; a user-approved process-local integer-accounting fix for the alternative prefetch offloader reaches a 32K-context endpoint and passes a parsed tool-call/result round trip. These runtime deviations and the bounded neutral smoke attempt are recorded in `RUNTIME_QUALIFICATION.md`; installation evidence remains in `SETUP_STATUS.md`. The original model and official wheel files are unchanged, but this is a labeled local compatibility profile, not proven hosted parity. No broad benchmark, training or competition submission was run. Infrastructure progress is not a measured agent gain.

## 2. Verified rules and official inventory

**Local feasibility follow-up:** after the initial runtime trials, the user authorized a same-architecture quantized stand-in. A Google 31B QAT Q4_0 GGUF plus matching QAT assistant, using pinned llama.cpp b11146 on the 4090, exceeded the requested 50 decode-token/s target (95–111 tok/s on three natural coding continuations). Both tool envelopes pass, but exact token parity with no-assistant decoding fails. See `SPEED_QUALIFICATION.md`. The subsequent unchanged-agent smoke resolved `rich_3894` in 173.12 seconds, with an explicit patch and 42 tests passed/four skipped in the clean official verifier. `GGUF_SMOKE_QUALIFICATION.md` records the real WSL/tool route, cleanup, inherited min-p 0.05 and a 16,384-token repetitive response recovered by the existing organizer nudge. This establishes usable local apparatus on one public task, not hosted numerical equivalence, general task accuracy or a measured agent improvement. Further speed tuning is deferred.

### Competition requirements

The [competition overview](https://www.kaggle.com/competitions/gemma-4-developer-agent) specifies `submission.zip`, with `agent.yaml` at its root, and the single permitted model alias `gemma-4-31b-it-qat-w4a16-ct` for every agent. Scoring is the fraction of tasks resolved. The global patch-generation allowance is 12 hours, including sandbox setup and excluding validation. Entry/team-merger deadline: 25 November 2026; final submission: 2 December 2026 at 23:59 UTC. The paper deadline is earlier, 12 November.

The [rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules) permit teams of up to five, one submission per day, and up to two selected final submissions. External resources must meet the stated public-access/reasonable-cost conditions. Private competition code/data sharing outside the team is restricted; public competition code sharing must follow the Kaggle forum/notebook and commercial-use open-source licensing conditions. Winner code carries Apache 2.0 and reproducibility obligations. The data-use license does not erase the rules' distribution restrictions. Read the full rules before accepting them; this paragraph is an engineering extract, not a substitute.

[Staff's budget clarification](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743063) says hosted tasks run sequentially, only four `eval_config.yaml` fields are read, and their hosted defaults impose no limit. At inspection time, exceeding 12 hours could error the whole submission; a change to score unfinished tasks as zero was planned, not confirmed shipped.

### What is available, and what was actually acquired

The [official data page](https://www.kaggle.com/competitions/gemma-4-developer-agent/data) and authenticated API expose **524 files / 22,416,766,904 bytes** in the current revision. The previous page description's 256 graph/embedding paths is stale relative to this listing. Counts below are from acquired files, not inferred from the old description:

| Component | Published contents | Local status |
|---|---|---|
| `tasks.jsonl` | 129 tasks: FastAPI 67, Rich 48, Requests 13, HTTPX **1** | Acquired; metadata recounted without printing patches |
| Task fields | ID, repo, base commit, issue, hints, reference patch, test patch, creation date | Acquired; no explicit FAIL_TO_PASS/PASS_TO_PASS lists in these records |
| Snapshots | 129 `.tgz` Git checkouts; README says forward history removed | Acquired; not all histories independently verified |
| Graphs | 127 commit-named JSON files; no task-alias files in current listing | Acquired; 127 unique repository/base-commit groups |
| Embeddings | 127 commit-named NPZ files, stored vectors keyed by node ID | Acquired; audited below |
| Task dependencies | 124 offline wheels | Acquired; not the separate inference wheelhouse |
| Sandbox | Two Dockerfiles, `imp.py`, `telnetlib.py`, `sandbox/setup.py` | Acquired and read; `Dockerfile.sandbox` built; Python/Git/pytest canary passes; task setup untested |
| Documentation and starter | README plus 10 sample-submission files | Acquired; includes/schema validated, not model-compiled/executed |

The same page describes roughly 120 hidden tasks, split between public/private leaderboards, from private repositories. Hidden runs withhold reference patches and test patches from the agent. The public tasks have reference solutions and verification tests; the hidden tasks themselves cannot be reproduced locally.

The separately published [official wheelhouse](https://www.kaggle.com/datasets/metric/gemma-4-developer-agent-wheelhouse/data), announced in a [staff discussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/742882), is downloaded and extracted under `official/wheelhouse/`. It contains 41 wheels. **These are harness/inference wheels, not the 124 task-dependency wheels.** They are not a complete offline dependency closure: for example, NumPy, PyTorch and cachetools must come from the surrounding environment or another source.

| Artifact | Version / size | SHA-256 |
|---|---|---|
| Wheelhouse ZIP | 867,219,638 bytes | `bd38a059933bf17d5b3e0b3c7140fee2b50bf75255fc27c5a539548595f24a09` |
| `swegemma` wheel | 0.2.7 | `d6f438cd6777089ac948b423a79310f2aca6decabfd031c43855594b7726a3a5` |
| `adk_submission` wheel | 0.2.11 | `215303ef0c2b784252a357742106a107d822f02e8ab02ad5b8e328d1ffd69857` |
| `adk_eval_core` wheel | 0.1.0 | `c25b76045302ef4758844612f16ddfcc92ac0c5448fb8fb8b553fc3bf6abc138` |
| Model archive | Kaggle variation v2; 19,348,664,473 bytes | `38f582f7f2c80323add914ccda760502c9464ca41ea158f44f66db8b9856f482` |
| Official README | 49,356 bytes | `3d6e57a13234cb4e783ba24eaab486459af76e0923ea4c6607cd41cc8961bbbb` |
| Public tasks JSONL | 1,984,455 bytes | `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6` |

Other pinned wheelhouse versions: Google ADK 1.36.1, Google GenAI 2.11.0, vLLM 0.19.1, Transformers 5.13.1, compressed-tensors 0.15.0.1, bitsandbytes 0.46.1. The vLLM wheel requires PyTorch 2.10.0, torchaudio 2.10.0 and torchvision 0.25.0, and actually contains Gemma 4 model, reasoning-parser, and tool-parser implementations. The `swegemma` package requires Python ≥3.12.

The [official model variation](https://www.kaggle.com/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct) is extracted to `official/model/weights-v2/`: weights, tokenizer, configuration, generation settings, processor settings, template, and model card. Source copies from the three harness wheels are under `official/src/`. No restricted competition files were obtained from a mirror or competitor's output.

**Access resolved:** the user joined and authorized official Kaggle CLI 2.2.4 as `raydestar`. Authenticated bulk ZIP downloads returned 404 in both browser and API, but ordinary file-list and individual-download APIs worked. `official/probes/acquire_competition.py` uses those official endpoints with pagination and at most four concurrent downloads. `official/competition/acquisition-manifest.json` records listing timestamps/sizes; `acquisition-receipt.json` records each SHA-256; `acquisition-failures.json` records sanitized failures. No credentials or temporary signed URLs are written into these receipts. Data remain ignored by Git.

### What the official sample actually is

The root agent declares all nine tools plus an analyzer `agent_tool`, with `skip_summarization: true`. The child has read and graph tools. Both use the required model, temperature 0.2, top-p 0.95, output cap 16,384, nominal thinking budget 4096 and thinking enabled. The sample budgets are nested under **`evaluation:`**: command timeout 60 seconds, 10 tools, one minute, 50 turns.

Both adapters target layer 0 `q_proj`/`o_proj`, rank 4, alpha 8, no DoRA, with BF16 A/B tensors. Their B matrices contain only zero bytes; under ordinary LoRA multiplication this implies zero initial weight delta, **not a trained performance contribution**. Correct runtime registration/loading still needs verification. The sample is therefore a mechanism demonstration, not our desired single-agent/no-adapter baseline.

Its prompt favors immediate localization, minimal edits, targeted tests and early submission. It also recommends error-message keywords for `search_similar_code`, contradicting the README's explicit symbol-query note and released executable behavior. Its blanket claim that any test-file modification automatically fails is stronger than the released verifier, which restores protected paths before applying evaluator tests. Treat sample prose as instructions, not proof of enforcement semantics.

## 3. Architecture and submission contract

### Configuration surface

Primary source: [schema.py](official/src/adk_submission/adk_submission/schema.py), [compiler.py](official/src/adk_submission/adk_submission/compiler.py), [config.py](official/src/swegemma/swegemma/config.py), and their resolver modules.

| Configuration | Released behavior |
|---|---|
| Agent classes | `LlmAgent` (default), `SequentialAgent`, `ParallelAgent`, `LoopAgent` |
| Common fields | `name`, `description`, child `sub_agents` entries using `config_path`, before/after-agent callback registry names |
| LLM fields | `model`, `adapter`, `instruction`, `output_key`, `include_contents` (`default` or `none`), parent/peer transfer flags, `tools`, `skills`, generation configuration, registered callback names |
| Tool references | Registry strings, or `agent_tool: {config_path: ..., skip_summarization: ...}` |
| Loop | `max_iterations`, bounded to 500 by competition limits |
| Extra keys | Rejected; arbitrary Python tool imports and code callbacks are not supported |
| Model identity | One distinct declared model across the package; the competition narrows this to the exact permitted alias even though the reusable registry knows other models |
| Includes | `!include` reads `.md`, `.txt`, `.yaml`, `.yml`, relative to the including file; root containment, no symlinks, depth ≤10 |

`SequentialAgent` orders children; `ParallelAgent` runs children concurrently; `LoopAgent` repeats them. These are orchestration controls, not independent task budgets. `output_key` can store an agent's result in ADK state. `include_contents: none` changes history inclusion; it does not create an independent repository checkout.

An `AgentTool` creates a child in-memory conversation, copies non-internal parent state, propagates state deltas back, and inherits parent plugins by default in Google ADK 1.36.1. Its conversational history is distinct; its bound repository tools and budget context remain shared. `skip_summarization` changes how the returned tool result is handled; it does not make the child's inference free. The child runner does not explicitly receive the parent's `RunConfig` in the released ADK code, so exact hard turn-limit behavior for nested agents still needs an execution test; shared plugin accounting and tool checks are present.

### Sampling and thinking: accepted versus effective

Accepted generation fields are `temperature` (≥0), `top_p` (0–1), `top_k` (≥1), `max_output_tokens`, `stop_sequences`, presence/frequency penalties, `response_mime_type`, `seed`, and `thinking_config`. Unknown fields, booleans in numeric fields, NaN and infinity are rejected. The competition layer caps output at 32,768 tokens and defaults it to 16,384.

`thinking_config` accepts `thinking_budget`, `include_thoughts`, and `thinking_level`. The competition limit object and README advertise 0–32,768 and default 4096; the README explicitly suggests zero to disable thinking. The actual schema requires an explicit numeric budget ≥1; **zero is rejected**. More substantially:

- Google ADK 1.36.1's `models/lite_llm.py::_get_completion_inputs` forwards temperature, output limit, top-p/top-k, stops, and penalties. Its whitelist omits `seed`, `thinking_config`, and `response_mime_type`.
- [The submission bridge](official/src/adk_submission/adk_submission/resolvers/generation.py) compensates for thinking only by setting `extra_body.chat_template_kwargs.enable_thinking`, and optionally `reasoning_effort` for low/medium/high. It does not forward the numeric budget.
- `include_thoughts=false` or level `none` disables thinking. True or a recognized positive level enables it. A numeric-only thinking configuration leaves the model's existing server/template defaults in effect.
- Consequently, seed acceptance does not establish reproducibility, and a nominal 4096 thinking budget is not evidence of a 4096-token reasoning cutoff. This conclusion concerns the released stack; hosted overrides remain uninspected.

### Package contents and deterministic computation

The released validator allows only `.yaml`, `.yml`, `.md`, `.txt`, `.py`, `.json`, `.safetensors`. Total unpacked size is ≤3 GiB (3,221,225,472 bytes), including adapters. Additional limits: 10,000 files; 1,000 YAML files; 50 MiB per YAML file and per skill directory; 1,000,000 characters per instruction and 10,000,000 in aggregate; 500 agents; hierarchy depth 50; 1,000 skills. All symlinks are rejected. A separately confirmed compressed-ZIP limit was not found in the acquired code.

Prompts, configuration, JSON/text resources, Python skill scripts, and safetensors adapters therefore fit the contract. Wheels, native binaries, `.sh`, `.npz`, `.npy`, archives nested as resources, and arbitrary file extensions do not. A Python file being permitted is not permission to replace the host evaluator or register an arbitrary host-side tool.

Skills use `SKILL.md` directories and the ADK skill loader. Python scripts execute through the supplied sandbox executor. This is a legitimate route for deterministic search, AST indexing, test selection, output reduction, and diff checks. Use the standard library first; the task sandbox is offline and does not promise every package installed on the host. Tools can create runtime scratch resources; keep them outside the submitted working tree, such as `/tmp`, where appropriate. Do not bundle an alternate model or use scripts to defeat model restrictions.

The discovery code accepts some alternative root filenames and fallbacks. Use **`agent.yaml`** anyway: the competition's published contract is stricter than this reusable helper.

### One task's lifecycle and reset boundaries

Source: [agent_runner.py](official/src/swegemma/swegemma/harness/agent_runner.py), [container_setup.py](official/src/swegemma/swegemma/harness/container_setup.py), [verification.py](official/src/swegemma/swegemma/harness/verification.py), [evaluate.py](official/src/swegemma/swegemma/evaluate.py).

1. The evaluator loads the task and identifies its base snapshot and graph/embedding resources. Reference solution/test fields exist on the evaluator side for public development; they are not part of the initial agent prompt.
2. Agent sandbox A is created. The snapshot is extracted into `/workspace`; dependency/setup work runs; an evaluator baseline Git commit/tag is established. A shallow directory listing, capped at 150 entries, is collected for the prompt.
3. The submission is compiled with the closed tool registry, model registry, skill executor, limits and adapters. A fresh in-memory ADK session receives the issue and optional hints. The prompt includes repository context, budget guidance and available graph guidance. Graph data is read by host-side tools; the source does not promise that raw graph files are mounted inside `/workspace`.
4. The agent session starts. Model inference and tool use iterate. Source edits and scratch files persist between turns and subagent calls in the same sandbox. Each shell command is a new `/bin/bash -c` invocation: files persist, but shell-local `export`, variables and `cd` do not automatically carry to the next command.
5. `submit_patch` performs intent-to-add and a binary Git diff against `_swegemma_baseline`, falling back to HEAD. It can be called repeatedly; the final captured patch is used. The runner can also capture a working-tree diff when the agent stops without explicit submission. Up to three continuation nudges may be sent before this fallback.
6. Agent sandbox A is destroyed. Verifier sandbox B starts clean from the original snapshot and setup. It applies the captured agent patch, restores protected test/configuration paths, applies the evaluator's test patch, refreshes setup and runs selected pytest tests with a JUnit report.
7. The verifier checks actual test execution, not just process exit code: missing/empty/malformed JUnit, zero passing tests, failures/errors, or missing required passing nodes can fail validation. Results, patch, logs and trace are written. B is destroyed. No task-specific workspace or ADK session is deliberately carried into the next task.

The Docker defaults in [sandbox/docker.py](official/src/swegemma/swegemma/sandbox/docker.py) are network `none`, 4 GiB RAM, a two-CPU quota, `/workspace`, and no GPU device request. The acquired README confirms 4 GiB/2 CPUs for hosted task containers. Model inference happens outside this task container. The subprocess backend does not reproduce Docker's isolation and should not be the fidelity baseline.

**Important reset distinction:** steps 6–7 above describe the released local default, `reuse_containers=False`. The README describes hosted **warm pooling** with `reuse_containers=True`: workspace/session state is reset, but the physical container may be reused. Source cleanup kills leftover processes and clears `/workspace`, temporary/root files and named Python injection files; it does not reinstall every site-package or recreate the whole filesystem. Do not assume arbitrary mutations outside those cleanup paths are reverted. This is a reproducibility/order-effect concern, not an invitation to exploit cross-task state.

The data documentation describes `/wheels` installation. The released Docker path can instead stream unpacked dependency wheels directly into Python 3.13 site-packages to avoid copying the wheelhouse per task. Some editable-install fallbacks suppress errors. The acquired standalone setup script picks the highest numeric wheel version per normalized distribution and strips requirement constraints when collecting dependency names; it is not a reconstruction of each repository's original dependency lock. The harness's actual wheel injector has a separate CPython-3.13 compatibility filter before version selection. This matters because the 124 supplied wheels include four cp312 and four cp313 binary wheels alongside 116 universal wheels; do not blindly install every wheel into either Python version. Inspect setup logs and test collection; successful container creation alone proves little. Agent-side tests are enabled by default in the local wheel and documented as enabled in the README; actual hosted overrides still require a trace.

**Context-management distinction:** README section 7.2 documents ADK compaction `(interval=5, overlap=2, token_threshold=14336, retained_events=5)` and caching `(min_tokens=2048, ttl=1800 seconds, interval=10)`. The local `EvalConfig` defaults both configurations to `None`; the stock CLI exposes no matching settings. The runner passes them to ADK only when supplied. Supply and record them via the Python API before claiming hosted parity, and measure any summarizer calls/retries rather than treating compaction as free. Provider-side cache effectiveness is not proven merely by the ADK config.

## 4. Local environment and feasibility

Live checks found Windows Docker server 29.7.2, WSL2 Ubuntu-22.04, an RTX 4090 reporting 24,564 MiB, driver 596.21, and Windows Python 3.12 available alongside default 3.11.9. Ubuntu's default Python is 3.10.12; `uv` is installed at `/home/raydestar/.local/bin/uv`. Setup added project-managed CPython 3.12.14 under `/home/raydestar/gemma4-recon`, without replacing the system interpreter. The initially absent Docker socket was restored after the user enabled integration. Ubuntu now reaches Docker Desktop 4.90.0 / Engine 29.7.2 and the same sandbox image. The agent did not initiate Docker/WSL/PC restarts.

**Observed dependency discrepancy:** the 41 supplied wheels cannot all coexist in one environment. Google ADK 1.36.1 requires Starlette `>=0.49.1,<1`, but supplied prometheus-fastapi-instrumentator 8.1.0 requires `>=1,<2`. The installed harness (174 packages) and inference (179 packages) therefore use separate environments connected over HTTP. Strict inference resolution also fails: supplied xgrammar 0.2.5.post1 requires Transformers `<5`, conflicting with supplied Transformers 5.13.1. The user approved upstream **xgrammar 0.2.8** in **`inference-local-compat-v1`**; its metadata accepts the official Transformers version. No supplied primary harness/model/vLLM/Transformers artifact was replaced. Both installed dependency checks pass, with failure logs and successful resolutions/freezes retained in `official/setup`. This establishes installation consistency, not inference correctness or hosted parity.

The real installed compiler accepts the staged six-tool `LlmAgent`. The official `Dockerfile.sandbox` built through the Windows client as `swebench-sandbox:recon`, image `sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6`; a network-disabled disposable canary reports Python 3.13.15, Git 2.47.3 and pytest 9.1.1. The subsequent real clean-verifier controls on `rich_3894` produce unchanged = 1 failed / 41 passed / 4 skipped and reference = 42 passed / 4 skipped. Reference content remains evaluator-side.

**Runtime qualification changed the recommendation:** the original `--cpu-offload-gb 8` launch fails in PyTorch compilation; adding `--enforce-eager` exposes vLLM's explicit input-batch-reinitialization/CPU-offload guard. Neither failure is an OOM result. The alternative prefetch backend has an independently reproduced integer-byte-accounting bug. The user approved a process-local correction, leaving installed packages and safety guards untouched. With eager mode and prefetch of one layer per two, the exact checkpoint reaches readiness after 115 seconds and completes the synthetic tool round trip. That is local transport/capacity evidence, not numerical parity or coding capability. Details and hashes are in `RUNTIME_QUALIFICATION.md`.

The official checkpoint is compressed-tensors W4A16, group size 32, with BF16 activations and some unquantized components. It is not GGUF or bitsandbytes NF4. The actual model file is 23,265,352,448 bytes; its safetensors header reports:

| Component | Serialized tensor bytes |
|---|---:|
| Language model | 19,295,026,200 |
| LM head | 2,818,572,288 |
| Vision tower | 1,139,100,768 |
| Vision projection | 12,386,304 |

These sum to 21.6673 GiB. They are **storage measurements**, not an observed VRAM requirement. Weight tying, loader behavior, quantized kernel packing and skipping vision can change residency. At inspection the display/other workload already used about 2 GiB of GPU memory.

The actual text configuration has 60 layers: 50 sliding-window layers (window 1024; 16 KV heads; head dimension 256) and 10 full-attention layers (4 global KV heads; dimension 512). An illustrative BF16 cache calculation with separate K/V storage is:

`2 × 2 bytes × (50 × 1024 × 16 × 256 + 10 × 32768 × 4 × 512) = 3.28125 GiB per full 32K sequence`.

This is an architectural estimate, not vLLM allocation telemetry; hybrid-cache management, padding and K=V implementation affect it. The model's nominal 262,144-token maximum is not the competition's documented context allocation. The README specifies **4× L4, tensor parallel 4, GPU memory utilization 0.80, context 32,768, automatic tool choice, `gemma4` tool/reasoning parsers, and thinking enabled in default chat-template kwargs**. Those are now primary documented settings, though the private launcher itself remains uninspected. Its approximate 16–18 GB weight-footprint table is not the same measurement as our 21.67 GiB checkpoint tensor payload; loading/tied-weight/vision behavior must be measured before treating them as contradictory resident-memory claims.

Recommended development path:

- Run the harness under Linux/WSL in `.venv-harness` and model serving separately in `.venv-inference-local-compat`, both Python 3.12.14. Repository tests run in the Python 3.13 task Docker image; these are three different environments.
- Use the official vLLM wheel and downloaded checkpoint/template, exposed through an OpenAI-compatible `/v1/chat/completions` endpoint. Explicitly use the `gemma4` tool and reasoning parsers; the generic submission-server helper otherwise defaults to `hermes` and no reasoning parser.
- The 4090 prefetch/eager profile reaches a 32K-context endpoint, but the legacy offload profile fails. Offload preserves the checkpoint while sharply changing latency. [vLLM documents](https://docs.vllm.ai/en/stable/configuration/engine_args/) that offloaded weights traverse the CPU/GPU boundary during forward passes. System RAM capacity does not imply adequate token speed. Keep the local compatibility profile explicit and qualify numerical behavior before treating it as hosted parity.
- For the first reliable 32K run, choose one 48 GB CUDA GPU, approximately 64–128 GB host RAM and enough disk for data, model, environments and results. Capacity is inferred, not benchmarked. For hosted timing comparison, prefer the README-documented 4× L4 topology and serving settings above.
- Keep one warm model server for short paired batches and use sequential harness tasks. Rent compute in bounded batches; retain results locally and stop the server when the batch ends. Dollar cost is `instance hourly rate × elapsed instance hours`; no provider purchase or price assumption is made here.

The current [vLLM Gemma recipe](https://docs.vllm.ai/projects/recipes/en/latest/Google/Gemma4.html) supports compressed-tensors QAT serving and the Gemma-specific parsers. It describes a newer moving stack, so it cannot establish parity with the pinned competition wheel. Transformers supports the architecture and the reusable server helper has a Transformers backend, but throughput and tool-format parity of this particular quantized artifact are unproven here. The model card lists a separate GGUF distribution for llama.cpp; using that would change the artifact/runtime and cannot be presented as faithful evaluation of this competition checkpoint.

**Tokens/second:** the prefetch/eager smoke's server logs show roughly 1–1.4 generated tokens/second in recent ten-second windows. These are observed rolling server metrics, not a controlled dedicated-GPU throughput benchmark or a general 4090 claim. Other Docker jobs appeared during the run. Endpoint request times, usage and startup-only GPU samples are retained in the runtime receipt; full long-context performance and hosted parity remain unqualified. This speed can make a four-minute local agent cap a hardware/runtime bottleneck rather than a fair model-capability test.

**Observed neutral smoke:** `rich_3894` timed out at the four-minute agent cap (245.31 seconds including task overhead), with no completed tool calls, no patch and no agent-patch verification. The first response was still generating. Zero serialized LLM/token counters reflect the missing completed response event, not zero inference expenditure. This rejects the current serving profile as a useful four-minute baseline; it does not establish inability to solve the coding task. The model server was shut down and checked idle afterward. No 24-task screen was launched.

Exact commands and their validation status are in `BOOTSTRAP.md`. No cloud machine was provisioned and no inference process is left running.

## 5. Explicit budget model

Let `S_i` be task setup, `A_i` agent-session elapsed time, `F_i` patch capture/cleanup overhead, `V_i` clean verification, and `O` other hosted overhead. A conservative planning equation is:

`hosted generation time ≈ O + Σ(S_i + A_i + F_i) ≤ 43,200 seconds`; validation `ΣV_i` is excluded by the overview. The precise placement of all model-server startup and teardown overhead remains unpublished in the acquired source.

`A_i` contains inference/prefill, generated thinking and answer tokens, tool execution, tests the agent chooses to run, orchestration, model retries/backoff and output processing. Parallel children can overlap work but do not create extra allowance.

| Work or limit | Local released behavior | Hosted qualification |
|---|---|---|
| Setup / Docker startup | Before `start_agent_session`; outside ordinary per-agent elapsed time | Included in global 12 hours |
| Model calls and retries | Consume session elapsed time; model content events count as turns | Exact retry-to-turn accounting needs a trace |
| Counted tools | Shell, read, write, edit, graph tools; attempted execution increments before tool-specific failure | Shared task budget |
| Status / patch submission | No tool-call increment; still subject to time checks | They are not a source of extra model turns |
| Skill script | One budget check/increment per executor call; same sandbox | Executor timeout currently uses **task-start**, including setup |
| Skill resource loading / AgentTool wrapper | Not the nine-tool decorator; no blanket one-call-equals-one-count assumption | Instrument separately; child workspace tools still count |
| Agent-run tests | Shell or skill wall time and tool budget | Consume generation allowance |
| Final clean verification | After agent phase | Excluded from global budget per overview |
| Per-command timeout | 300 seconds by local default; shell uses min(command limit, remaining agent time), with a 5-second remaining-time floor | `timeout_seconds` is one of four hosted fields |
| Per-task session | Local CLI default 60 minutes | Hosted default reported unlimited; set `max_time_minutes` explicitly |
| Tool cap | Local default none | `max_tool_calls` honored |
| Turn cap | Local default unspecified, runner fallback 500 | `max_turns` honored; orchestration edge cases need smoke proof |
| Context | 32,768 documented; input/history/tool schemas and outputs share capacity | README supplies compaction settings; CLI does not enable them by default |
| Output | 1–32,768 requested tokens; local default 16,384 | A request maximum does not create extra context |
| Token/USD total | Supported by local `EvaluationBudget`; usage depends on model metadata | Not among the four hosted `eval_config.yaml` fields |

Only `timeout_seconds`, `max_tool_calls`, `max_time_minutes`, and `max_turns` under the root **`evaluation:`** mapping are reported honored in hosted `eval_config.yaml`. The local CLI does **not** load that file; pass the four flags yourself. The README says defaults of 60 minutes/100 tools/500 turns/300-second commands, while staff's clarification says the four hosted defaults are unlimited. Pin explicit values and preserve this discrepancy; do not assume the prose is the current private entry point. No additional published positive minimum/maximum was established. Zero/negative limits should not be used as a disabling convention.

The README describes five retry attempts with a 2-second initial delay. Released `ModelRetryPlugin()` defaults to **3 seconds**, and the local runner instantiates it without overriding that value. Both use exponential backoff. Exact hosted overrides, nested provider retries and turn accounting need a trace.

For approximately 120 tasks, 12 hours yields about 360 seconds/task **including setup**. A provisional 4-minute agent cap leaves roughly two minutes/task for setup and other overhead, but this is a planning allocation, not an optimized setting. Measure the setup tail and forecast the full run with margin before using the daily submission allowance.

A useful objective is strict tasks resolved per hosted generation-hour, alongside absolute resolution. Cutting tokens is not a success if it cuts correct patches more quickly.

## 6. Available tools, graphs, and other controls

### All nine registered tools

Source: [tools directory](official/src/swegemma/swegemma/tools/). Successful tool responses are JSON strings with `status: ok`; errors generally include `status: error`, `error_type`, `error_message`, and optional `details`. A low-tool-budget warning is appended when a cap of at least 20 has ten or fewer calls left. Error text returned to the model is not a task-level causal diagnosis.

| Tool and exact public arguments | Successful payload / limits | Practical failure and cost |
|---|---|---|
| `run_command(command: str)` | `stdout`, `stderr`, `exit_code`; each stream clipped to 5,000 characters by default, without a truncation flag | `/workspace`, Bash, offline Docker. Nonzero exit gives `CommandError`; timeout can omit useful partial output. One call can perform many deterministic operations, but all runtime counts. Save verbose logs and emit selected failures. |
| `read_file(filepath: str, start_line: int or null, end_line: int or null)` | `filepath`, `content`, start/end/total lines, `is_truncated`; 1-based inclusive; 150 lines and 10,000 characters by default | UTF-8 replacement decoding; missing file/path escape/range errors. A full file is copied/read before clipping, so small output is not necessarily small I/O. |
| `edit_file(filepath: str, old_string: str, new_string: str, allow_multiple: bool=false)` | `filepath`, occurrence count, matching strategy, diff, truncation flag; diff clipped to 5,000 characters | Existing nonempty file only. Exact → flexible whitespace → regex matching; ambiguity usually fails unless explicitly allowed. A successful edit is not a syntax check. Inspect the diff. |
| `write_file(filepath: str, content: str)` | `filepath`, size in Python string characters | Creates parents; overwrites the file. Large input spends generated tokens and can overwrite unrelated content. File/path failures return `FileWriteError`. |
| `get_status()` | Used/remaining tool calls when capped; time remaining when capped; patch status/size; configured turns and command timeout | No tool-call increment. It does not provide a complete token/turn telemetry ledger. Still requires a model/tool round trip. |
| `submit_patch()` | `patch_size`, `files_changed` | No tool-call increment. Git diff failure is explicit; empty diff can still be captured. Intent-to-add can include unwanted new scratch files. Capture is not validation. |
| `get_code_neighbors(node: str, edge_type: str or null=null, max_neighbors: int=50)` | Query node, neighbor-name list, count | Incoming and outgoing neighbors merged, deduplicated, sorted, then capped. Direction is lost in this output. Edge filters are case-sensitive. Missing/unresolved symbols may return an empty successful result. |
| `search_similar_code(query: str, k: int=10)` | Query, results with `node_name`, full `code`, cosine `similarity` rounded to four decimals, count | Resolves a graph symbol then looks up its stored vector. No arbitrary text encoder. Full snippets are not clipped by the ordinary stdout cap; large k can flood context. First use loads/indexes resources; later calls cache results. |
| `get_code_subgraph(nodes: list[str])` | Resolved node IDs, directed edges `{from,to,type}`, node/edge counts | Induced graph of the supplied symbols only. It does not expand their neighborhood. Unresolved names disappear. No ordinary stdout clipping. |

Every registered tool except status/submission is budget-gated. Graph computation happens on the host, but its wall time still lies within the agent session. Hosted tool latency and token costs remain unmeasured; the CPU-only retrieval check below is narrower. Large output also increases later prefill/context cost; “one tool call” is not “cheap.”

### What the supplied graph actually offers

The reader constructs a directed multigraph from serialized nodes and edges. Node text can contain source code; identities use qualified symbol strings, with reader support for repo-qualified forms. Resolution tries exact, suffix and more permissive name matches, selecting among ambiguities. Short names can therefore resolve to an unintended symbol. Prefer full IDs and verify the repository source.

The graph-building program and embedding encoder identity/training provenance were not found in acquired artifacts. We cannot claim a particular static-analysis algorithm, multilingual coverage, or semantic embedding model. The available development repositories are Python. Actual retrieval computes cosine similarity over stored vectors; 128 is a fallback dimension constant, while the acquired vectors are all **256-dimensional float32**. The reader can pad/truncate inconsistent dimensions, but this revision's audited headers are consistent.

The [community graph audit](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/742911) reported 129 empty graph paths and 129 empty embedding paths from lost hard links, no async-function coverage in its 305-function audit, almost complete ordinary-function/class coverage, and only `calls` edges. It associated async coverage with 16 of 121 analyzable reference fixes. That reference-patch result is external evidence, not our own analysis.

**Our current-revision audit:** all 127 commit-named graph/embedding pairs are nonempty and map to all 129 task records. There are no task-alias files or zero-byte files in the current 524-file listing. Across the 127 graphs: **367,985 node records** (300,316 function-root snippets, 67,669 class-root snippets), **452,588 edges, all `calls`**, and 367,985 corresponding float32 vectors of shape `(256,)`. No listed node lacks a vector and no vector key lacks a listed node. These totals repeat symbols across commits; they are not unique-code counts. The former empty-alias problem is not reproduced in these bytes; that does not prove a private hosted deployment changed.

No node snippet parses with an `AsyncFunctionDef` as its root. One SHA-selected snapshot per repository gives:

| Snapshot | Parsed Python files | Source async definitions | Standalone async-root graph snippets |
|---|---:|---:|---:|
| `fastapi_11355` | 1,202 | 1,129 | 0 |
| `httpx_3672` | 45 | 100 | 0 |
| `rich_3894` | 190 | 1 | 0 |
| `requests_7505` | 37 | 0 | 0 |

This confirms a current representation gap, not complete symbol-level recall: async methods may occur inside a class snippet, and we did not identity-match every source definition to every node or inspect reference fixes. A caller/callee tool cannot be assumed to expose missing async definitions independently.

A direct released-source probe on `rich_3894` loaded its graph/embeddings in **0.638 seconds**, then ran an uncached five-neighbor similarity lookup in **0.012 seconds** on Windows. A known symbol returned five results totaling 2,161 code characters; unmatched prose returned zero. Application caches were cleared, OS disk cache was uncontrolled, and this was one observation on the workstation—not a hosted latency benchmark, token measurement, relevance judgment or solve improvement. Raw aggregate receipts are in `official/competition/bundle-audit.json` and `graph-audit-details.json`; `official/probes/audit_bundle.py` reproduces them without emitting problem statements or patches.

| Use | Increment beyond ordinary search | Evidence boundary |
|---|---|---|
| Initial localization | Potentially little when no seed symbol exists | Natural-language semantic search is absent in this release |
| Analogous implementation | Stored-vector nearest neighbors of a known function may find code with different names | Similarity quality and solve lift unmeasured |
| Impact analysis | Call adjacency can expand beyond a textual occurrence | Missing/dynamic/async edges and mixed directions limit confidence |
| Test identification | Possible if tests are represented and call targets resolve | Test coverage of supplied graph not established |
| Dependency tracing | Known call edges only | Do not infer an import dependency graph from tool docstring examples |
| Context selection | Small induced graph can explain relationships among already selected symbols | Large code snippets may cost more context than they save |

The executable probe in [verify_contract.py](official/probes/verify_contract.py) uses a three-node synthetic fixture. It confirms known-node similarity, empty unmatched prose retrieval, case-sensitive edge filtering, no implicit subgraph expansion, rejection of zero thinking budget, the thinking bridge behavior, and baseline schema validity. It now also validates the acquired sample directory/includes, both agent schemas and the `evaluation:` budget root. These are schema/source checks, not full model compilation or task execution. The separate bundle audit above exercises actual data; neither predicts leaderboard performance.

### Cheap deterministic work worth testing

Issue identifiers, file paths and traceback frames can be extracted once; a bounded search can return filenames and line ranges. Python `ast` can index sync/async definitions, classes, imports, signatures and nearby tests without GPU inference. Test collection can produce node IDs; a focused test runner can emit exit code, counts and the shortest relevant traceback. Git status/diff can find unintended files, whitespace errors and suspiciously broad changes. Static import inspection can identify missing dependencies before speculative package installation. A compact notebook or JSON record can preserve the issue, hypothesis, edited paths, test command and remaining budget across turns.

`rg` is preferable if present, but the inspected official Dockerfiles do **not** install it. Portable `git grep`, Python and standard shell tools provide fallbacks. Repository history is limited to the provided snapshot; do not depend on future commits or network access. These computations still use CPU and wall time, but can replace several model decisions with one bounded tool call. No such agent workflow was implemented during this recon.

### LoRA and training: capability, conditions, unresolved compatibility

Adapter discovery groups PEFT directories by `adapter_config.json`/adapter model filenames and registers path-derived names. An agent can use the common base alias plus an `adapter` reference; different children can request different registered adapters. Total adapter data shares the 3 GiB package cap. The reusable vLLM server code has actual defaults of eight active adapters and rank 128, despite stale docstrings saying four and 64. The acquired README now confirms hosted `enable_lora=True`, `max_loras=8`, `max_lora_rank=128`; successful loading of our eventual adapter on the quantized base remains unverified.

The supplied vLLM Gemma implementation declares LoRA support and packs attention/MLP projections. Candidate text targets include attention projections and `gate_proj`, `up_proj`, `down_proj`, but full-attention K=V handling and packed names require an adapter-load test. Do not assume every conventional q/k/v/o target exists independently in every layer, or that multimodal modules are supported adapter targets.

[PEFT's quantization guide](https://huggingface.co/docs/peft/developer_guides/quantization) supports the general QLoRA recipe: frozen quantized base, trainable adapters, k-bit preparation, and selected linear modules. It does **not** establish that this inference-packed W4A16 artifact can be trained directly by that recipe. Training a compatible higher-precision base with NF4 loading and then serving an adapter on the fixed competition checkpoint needs an explicit compatibility and behavior check. A 24 GB long-trajectory 31B training run is not demonstrated; a 48–80 GB GPU is a more reasonable investigation platform, with actual sequence length/rank/optimizer memory measured before any campaign.

Possible later datasets: permissively licensed issue/fix pairs from disjoint repositories, reproducible synthetic bug tasks, and successful tool trajectories generated using inputs/teachers whose terms allow the intended use. Public SWE-bench-style data can overlap popular repositories and issues; deduplicate by repository, issue, commit ancestry and patch similarity, and freeze time/repository splits. Public development reference patches may be useful as post-run diagnostic labels, but training on them destroys their value as held-out evidence. Teacher-generated examples should be verified by execution, not accepted because a larger model wrote them. The rule for the deployed agents is clear; specific external-teacher data eligibility should be confirmed before an expensive distillation campaign.

**Training trigger:** after a working harness and simple workflow controls, at least ten trace-reviewed failures on a frozen set repeatedly exhibit a learnable behavior defect (e.g. malformed edits/tool arguments or a specific reasoning gap) despite having the necessary context and sufficient time. A small, disjoint imitation pilot must then improve that defect and strict repair success under the same fixed runtime budget. Missing wheels, broken graph files, bad prompts, ignored parameters, or slower inference are not training problems.

## 7. Provisional failure taxonomy and evidence ledger

No task-level failure frequencies were measured here. The taxonomy combines observed contract hazards with categories to assign only after reviewing traces. Store one primary terminal category, optional contributing categories, and the exact evidence pointer. Preserve `unknown` when the trace is insufficient.

| Class | Minimum evidence for assigning it | Candidate isolated intervention |
|---|---|---|
| Infrastructure/setup | Container, install, import or test-collection failure before meaningful repair | Dependency/setup preflight |
| Model transport/parser | Endpoint error, retry sequence, malformed tool envelope | Endpoint/tool round-trip qualification |
| Resource unavailable | Missing/corrupt graph or unresolved query contract | Capability check and repository-search fallback |
| Localization | Agent edits an irrelevant area; post-run reference/causal inspection supports mismatch | Bounded identifier/AST search |
| Issue interpretation | Trace and patch target a behavior inconsistent with the supplied issue | One explicit behavior/reproduction statement |
| Wrong repair at right location | Relevant code edited but required behavior still fails | Nearby-implementation or edge-case inspection |
| Regression / excessive scope | Previously passing behavior breaks, or unrelated edits cause failure | Diff review and neighboring tests |
| Test selection/omission | Suitable available test found but skipped, or wrong test target chosen | Bounded test discovery or mandatory focused check |
| Edit mechanics | Wrong replacement occurrence, parse error, partial file write | Exact-match edit feedback plus syntax check |
| Context pressure | Provider length error, truncated indispensable output, or demonstrably lost issue state | Bounded output and compact state note |
| Exploration/reasoning overrun | Trace spends budget before implementation/verification | Explicit phase/time allocation |
| Tool/command failure | Concrete failed call or timeout, with recovery path absent | Small recovery instruction or parsed failure summary |
| Missing/incomplete patch | Empty capture, omitted new file, unfinished diff | End-of-task status/diff/submission check |
| Verification mismatch | Agent-side check passes but clean verifier fails due to environment/reset/test differences | Clean reference and baseline controls |

The visible public baseline notebook is mainly source and bundle-building logic; it is not a corpus of complete scored agent trajectories. Its aggregate score cannot tell us which category dominates. The host's timeout discussion and graph audit justify investigating those hazards, not generalizing a failure distribution.

### Baseline and ledger design

Use one `LlmAgent`, the permitted model, six ordinary workspace/status/submission tools, a short neutral instruction, no adapter, no children and no skill. This defines a transparent **near-official baseline**, intentionally simpler than the acquired official sample. Its measured capability will still include the organizer prompt, verification instruction, retry plugin and continuation nudges; it is not an unscaffolded model benchmark. Retain the official sample as a separate control rather than silently substituting it.

The acquired distribution makes the earlier six-per-repository plan impossible: HTTPX has one task. Revised pre-outcome plan: each 24-task arm has **10 FastAPI, 10 Rich, 4 Requests**. Order task IDs by SHA-256, retain the first representative per repository/base-commit group, use the first quota for screening and the next quota for confirmation. This prevents shared base commits crossing splits. Reserve HTTPX as a single final descriptive sentinel, not evidence of repository-wide generalization. The remaining tasks and sibling tasks stay unused. The hash-selected smoke task is **`rich_3894`**. `official/competition/experiment-split-v1.json` freezes IDs, commits and the task-file hash; no outcomes informed selection. Do not browse reference patches while authoring a solution or a task-specific instruction. The evaluator may read them; model-visible material must not.

For each run, preserve: experiment ID and arm; immutable task list; parent experiment; UTC start/end; Git commit **and dirty diff hash** (this repo currently has no commit); archive/config/prompt hashes; official wheel hashes; model version, weight/template/config hashes; actual outgoing generation fields; server launch command and hardware; task ID/repo/base commit; setup/agent/verification elapsed times separately; model events, retries, counted tools and all tool invocations; input/output/reasoning tokens when actually reported; peak memory; patch hash/size; tests attempted and test counts; strict resolved flag; error; taxonomy plus trace pointer. Null means unavailable, never zero.

The released harness stores `summary.json`, `task_results.jsonl`, `patches/<id>.patch`, `test_outputs/<id>.log`, `traces/trace_<id>.json`, and `logs/<id>.log`, subject to available output. Keep each repetition in a fresh result directory. Do not infer success from CLI exit status alone: its normal eval command returns zero after producing an evaluation summary, including unsuccessful tasks. Read task results and verifier output.

Even identical settings may differ because the adapter does not forward the YAML seed and GPU/server scheduling can vary. Use paired task order and repeated arms, with task-level paired uncertainty rather than treating repetitions as independent tasks. Runtime matching matters: a slower local backend can change which repairs finish under a wall-clock cap.

## 8. Competitive reconnaissance

This is an early snapshot, not a ranking forecast. The [leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard) showed 214 entries, top scores of 0.13 and a cluster at 0.12 during inspection. Those are performance observations for submitted artifacts, not explanations of their methods.

| Public artifact / approach | What was actually observed | Assessment |
|---|---|---|
| [Gemma 4 Agent Working Baseline](https://www.kaggle.com/code/leoprovorov/gemma-4-agent-working-baseline) | Inspected v2 source: analyzer-as-tool plus coder by default, single-agent option, lexical localization analysis, reproduce/test/diff instructions. Best score 0.06 explicitly linked to **v1**; v2 showed a 9-second notebook run and no output files. | Architecture is real; current-version solve lift is not established. |
| [Harness Guide & First Submission](https://www.kaggle.com/code/zhukovoleksiy/gemma-4-harness-guide-first-submission) | Listing displayed score 0.10 | Weak aggregate performance evidence; no isolated causal result inspected. |
| [Black Cat SWE Agent — Second Strike](https://www.kaggle.com/code/lucifer19/black-cat-swe-agent-second-strike) | Listing displayed score 0.06 | Submission-level evidence only. |
| [Dual-Space Spectral Graph SWE Agent](https://www.kaggle.com/code/avikdas567/dual-space-spectral-graph-swe-agent-for-gemma-4) | Public listing; no score displayed in that snapshot | Graph/spectral direction is being explored; effectiveness unestablished. |
| [GraphLoc audit](https://www.kaggle.com/code/zzgtylors/graphloc-auditing-gemma-4-agent-code-graphs), [coverage audit](https://www.kaggle.com/code/woldywei/gemma4-graph-coverage-audit), [async resource](https://www.kaggle.com/code/sayandeepghosh/gemma-4-paper-track-async-codegraph-resource) | Public listings plus the separately inspected detailed graph discussion | Diagnostic/resource work already exists; novelty requires more than rediscovering missing async nodes. |
| Reviewer agents, budget sweeps, trajectory LoRA | Proposed in the inspected baseline notebook | Plausible proposals, not demonstrated gains there. |
| RL, distillation, specialist adapters, dynamic tool selection | No matched, reproducible competitive result established in this survey | Open hypotheses; absence of evidence here is not proof nobody is trying them. |

One concrete ineffective instruction is visible in both the inspected public baseline and official starter: error-message/keyword queries to `search_similar_code`. The released source, README query-resolution note and synthetic probe show why unmatched prose fails. This does not establish that either complete agent is ineffective. Upvotes and titles were not used as quality evidence.

## 9. Unknowns that still matter

1. Running private scorer image and exact dependency pins. Official files and public wheel sources are acquired, but cannot prove every private wrapper override.
2. Hosted model artifact version/hash, full command beyond documented flags, effective sampling/cache/compaction behavior and retry accounting. The README resolves many settings; the local resolver still has older default version entries, so do not rely on automatic path selection.
3. Whether the global-timeout scoring change has shipped; current graph revision/async behavior in hidden tasks.
4. Whether public verifier setup matches private verification, and whether documented test access/resource limits have runtime overrides.
5. Graph generation code, embedding encoder/provenance, complete cross-file/test coverage and retrieval relevance. Static real-data audit is not solve-quality evidence.
6. Endpoint operation, peak memory and throughput on this 4090 with the official checkpoint. No evidence yet that offloading meets useful task budgets.
7. Successful nonzero LoRA loading and target-module compatibility on the fixed quantized model; documented rank/count caps alone are insufficient.
8. Per-task minimum/maximum hosted budget validation and exact global-overhead boundaries. The public wheel has no `swegemma.metric` module exposing the full hosted entry point.

These are reasons to run qualification checks, not reasons to build speculative abstractions around missing facts.

## 10. Participation risks

The most expensive failure would be optimizing against a different executable contract: silent generation-field loss, stale data, different template/parser, slower offloaded timing, or missing test wheels. Small public task counts and four repositories encourage overfitting. Repeated leaderboard probing spends the one-submission/day allowance and can become informal tuning on a hidden set. Multi-agent designs add repeated prefill, shared-budget contention and attribution difficulty. Training adds a second compatibility and contamination problem before we know whether the workflow is the bottleneck.

Storage is material: the retained model archive and extracted weights together use about 40 GiB, plus the wheelhouse/source copies and **20.88 GiB** of newly acquired competition files. Future environments and Docker layers add more. Nothing was silently deleted to make room.

A clean negative result is valuable. A pretty trace viewer, a correct graph audit, a lower token count, or a successful adapter load is not strict repair improvement. Keep infrastructure/resource achievements separate from task solves.

## 11. Opportunity map and paper track

| Research seam | Mechanism and evidence | What would demonstrate value |
|---|---|---|
| Configuration observability | Released accepted/effective parameter mismatch is concrete | Captured requests show intended settings; repaired measurement changes conclusions reproducibly |
| Deterministic localization | Identifier/AST work can be done in bounded CPU calls; current semantic query contract is limited | Higher relevant-file recall and fewer exploration turns, followed by strict solve lift |
| Verification discipline | Clean evaluator reset and protected test paths make agent self-checks imperfect | More correct final patches without an offsetting timeout rise |
| Output economy | Shell/read truncation and unbounded graph snippets affect context | Lower prefill/context failures at unchanged or better solve rate |
| Budget allocation | Sequential 12-hour limit penalizes long unsuccessful attempts | More total tasks resolved under an equal full-run time envelope |
| Graph capability checks | Current commit files are nonempty; standalone async-node omission is reproduced; arbitrary-text retrieval is absent | Measured benefit conditional on real graph coverage, with a safe search fallback |
| Repair behavior training | Adapter mechanism exists; no baseline failure distribution yet | Disjoint strict lift after a trace-supported training target and load qualification |

These are mechanism/evidence pairs, not a scorecard based on architectural appeal. General repository algorithms are preferable to hard-coded knowledge of four development repositories because hidden repositories differ.

The [paper track](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper) is separate: main-competition participation is not required; original unpublished work is requested; the Kaggle Writeup is limited to 3,000 words, with supporting artifacts permitted. Deadline: 12 November 2026, 23:59 UTC. Judging gives equal weight to novelty, quality/generalization, relevance, verifiability and clarity. Awards are Overall Best Paper ($15,000), Best New Resource ($10,000), and Best New Application ($10,000).

Our assessment: a rigorous study of accepted-versus-effective agent controls, controlled workflow interventions, and their transfer across repositories could fit Overall Best Paper without inventing a training algorithm. A versioned diagnostic suite, annotated failure records, or reproducible harness resource could fit Best New Resource if it is useful, legally shareable and independently reproducible. Best New Application would need a substantive applied use beyond repackaging the competition agent. None is an award prediction. The resource idea already has nearby public work, so clean ablations, provenance and external replication would matter more than a new title.

Keep the paper hypothesis independent from the entry strategy. A well-supported null result about graphs or orchestration might be publishable even if it is not the highest-scoring agent. Reserve writeup time before the earlier deadline; do not tune the agent to produce an attractive paper story.

## 12. Recommended first experiments — maximum five

Run in this order, stopping when a prerequisite fails. All compute figures below are planning caps derived from a four-minute agent allowance, **not measured runtime**. Add setup/verification and server startup. For cloud accounting, one hour on four GPUs is four GPU-hours even if billed as one instance-hour.

### E0 — qualify the measurement path and establish the neutral baseline

- **Hypothesis:** a fixed simple agent can be evaluated repeatedly with faithful input, tool and verifier behavior, and produces a usable failure distribution.
- **One isolated comparison:** first verify the unchanged-repository control versus the supplied reference repair on the same public smoke task; then freeze the simple agent and repeat it without modifications. These are qualification controls, not a claimed agent improvement.
- **Metric:** actual outbound settings; tool round-trip success; reference pass / unchanged fail; exact test counts; trace completeness; setup/agent/verification times; strict baseline resolution and repeated-task variance.
- **Task set:** one hash-selected task for smoke, then the fixed 24-task screen, two repeats. Do not launch 129 tasks first.
- **Expected signal:** infrastructure controls behave as intended; repeated runs produce comparable, attributable outcomes; at least some strict repairs complete.
- **Compute/time:** smoke ≤8 agent-minutes for repeated agent attempts plus verification controls; screen ≤192 agent-minutes (48 × 4), plus overhead. Stop early on contract/setup failure.
- **Falsification:** reference fails for environmental reasons, baseline unexpectedly passes the purported fail-to-pass test, tool parser fails, effective settings differ, or traces cannot distinguish infrastructure failure from repair failure. Repair the apparatus before any optimization claim.

### E1 — bounded deterministic localization

- **Hypothesis:** repeated repository exploration is a material avoidable cost.
- **One isolated change:** add one bounded standard-library localization skill producing candidate files/symbol ranges from issue identifiers and Python AST; hold the rest of the prompt, tools, model and budget fixed.
- **Metric:** strict paired resolve delta, time/turns to first relevant edit, post-run file recall@5, total agent time and skill failures.
- **Task set:** same frozen 24-task screen; compare one control and one treatment repeat in interleaved order; confirm only if promising.
- **Expected signal:** lower localization cost and positive strict resolve delta, rather than recall alone.
- **Compute/time:** 48 task-runs ≤192 agent-minutes plus overhead; CPU index generation capped at ten seconds/task.
- **Falsification:** no reduction in localization cost, reduced recall, or no strict benefit while runtime/complexity increases. Do not add an embedding service to rescue the hypothesis mid-test.

### E2 — require a focused pre-submission test

- **Hypothesis:** omitted inexpensive verification loses otherwise repairable tasks.
- **One isolated change:** one explicit checkpoint to run the closest relevant available test (or issue reproduction if none is runnable) **after the final edit** and record its command/result before submission. The organizer already instructs verification, so this tests compliance/recency and result reporting, not the first introduction of testing. No reviewer child, localization changes, or new test-selection engine in this arm.
- **Metric:** strict resolve delta; verified-before-submit fraction; failures caught and corrected; command time; timeout rate.
- **Task set:** frozen 24-task screen with paired control/treatment order.
- **Expected signal:** more failing candidate patches corrected before capture, without exhausting the task cap.
- **Compute/time:** 48 task-runs ≤192 agent-minutes plus overhead; individual test command limit stays 60 seconds in both arms.
- **Falsification:** compliance rises but strict resolution does not, or extra test time causes equal/more previously solvable tasks to time out.

### E3 — measure the actual contribution of provided graphs

- **Hypothesis:** after a repository symbol is found, supplied graph/embedding information adds repair-relevant evidence beyond lexical/AST search.
- **One isolated change:** enable the three graph tools with a concise, correct symbol-query instruction; keep the same agent and budget. Audit resource availability before the run; do not secretly regenerate graphs only for the treatment.
- **Metric:** strict resolve delta; useful graph-call fraction; query failures; context bytes; time; results stratified by graph availability and async involvement.
- **Task set:** frozen screen, with eligibility labels determined before outcomes. If current artifacts are broken, postpone the repair A/B and report the capability audit as infrastructure evidence.
- **Expected signal:** useful non-lexical relationships reduce work or recover tasks; overall resolution improves.
- **Compute/time:** 48 task-runs ≤192 agent-minutes plus overhead; resource audit is CPU-only.
- **Falsification:** graph tools mostly return empty/irrelevant results, merely duplicate search, or consume context/time without a strict benefit. This would reject graph use in this configuration, not all code graphs.

### E4 — isolate thinking mode under an equal time budget

- **Hypothesis:** thinking on/off changes repair success per unit time enough to matter under the hosted limit.
- **One isolated change:** `include_thoughts: true` versus `false`, after E0 confirms the actual `enable_thinking` request/template behavior. Hold sampling, output cap, prompt and all budget fields fixed. Do not label this a numeric thinking-budget sweep.
- **Metric:** strict resolve delta, generation tokens, time to first tool, completed repair attempts and timeout rate.
- **Task set:** frozen screen, two paired repeats because output is stochastic; use the confirmation set only for the selected candidate.
- **Expected signal:** a repeatable strict performance/time difference with an understandable trace mechanism.
- **Compute/time:** 96 task-runs ≤384 agent-minutes plus overhead. Run only if E0 traces show thinking consumes a consequential share of time.
- **Falsification:** outgoing controls do not change, observed differences disappear on repeat/confirmation, or any gain depends on unequal allowed time.

These are options for a staged sprint, not authorization to run all five now. Reuse an unchanged control only when its entire artifact/runtime/data contract is identical and its age/order does not introduce drift. Do not expand to LoRA or an elaborate multi-agent system merely because an early arm is inconclusive.

## 13. Go / no-go checkpoint

Proceed beyond the first sprint only when all qualification gates pass and at least one efficacy/economics gate is supported:

1. **Contract qualification:** legal bundle acquisition, official sample/readme reviewed, model/template/runtime pinned, parser round-trip working, reference/unchanged smoke controls correct, and all 24 screening tasks can reach a valid verifier result. Infrastructure error rate must be ≤5% across the repeated screen; preserve every excluded task and reason.
2. **Measurement quality:** ≥95% of runs have patch/result/trace provenance plus separate timing and a reviewable failure label. Missing telemetry is explicitly null. All agent-visible inputs exclude reference solutions and evaluator tests.
3. **Basic feasibility:** baseline strictly resolves at least 3 of 24 screening tasks in one repeat and at least 2 in the other, and there are enough non-infrastructure failures to analyze. These are modest predeclared project thresholds, not competition winning targets. A lower result triggers a bounded diagnosis, not immediate training.
4. **Intervention evidence:** retain a candidate only if it gains at least two net solved tasks on the 24-task screen across the predeclared paired analysis, then gains at least two net tasks on the disjoint 24-task confirmation set without material runtime regression. Report paired confidence intervals and discordant tasks; this small-sample threshold supports further investment, not a definitive scientific claim.
5. **Economics and runtime:** the measured setup/agent-time distribution projects a 120-task hosted run below 10 hours (two-hour margin), and the expected cost of one paired 24-task iteration fits a user-selected budget. No monetary budget was supplied, so cost acceptance remains a decision after a provider quote and measured timings.

If E0 fails, stop optimization and fix qualification. If simple workflow interventions show no repeatable gain and traces show correctly localized, well-tested but semantically wrong fixes with adequate time, investigate a bounded training/capability hypothesis. If traces instead show transport, setup, resource or budget failures, address those directly. If neither strict lift nor affordable iteration can be shown, do not escalate the architecture.

The next action is precise: use the bounded runtime qualification's outcome to establish a practical, labeled serving profile and a complete neutral trace before E0 screening. Docker and one-task verifier controls are now established; the local offload path has significant compatibility and speed costs. Do not launch the 24-task screen merely because the endpoint answers. The butler recommends evidence before chandeliers.
