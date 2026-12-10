# Gemma 4 local setup receipt

25 September 2026. **Installed; Docker and one-task verifier controls qualified; local model endpoint/tool round trip now passes.** See `RUNTIME_QUALIFICATION.md` for the serving deviations, failed startup trials and actual smoke outcome. Installation alone is not an agent-performance result.

## Completed

| Component | Observed result |
|---|---|
| Official data/model | Previously downloaded and hash-recorded; unchanged during setup |
| Project Python | CPython 3.12.14 under `/home/raydestar/gemma4-recon/python`; system Python untouched |
| Harness | `.venv-harness`: 174 installed packages; dependency check passes; official CLI help works |
| Neutral agent | Real installed compiler accepts one `LlmAgent`, six tools, no LoRA/subagent/skill |
| Inference dependencies | `.venv-inference-local-compat`: 179 installed packages; dependency check passes |
| Inference preflight | vLLM CLI help and launch flags verified; xgrammar and Gemma 4 tool/reasoning parsers import successfully |
| Task sandbox image | `swebench-sandbox:recon` built from the supplied `Dockerfile.sandbox` |
| Sandbox canary | Network-disabled disposable container passes Python/Git/pytest checks; package freeze recorded |
| Ubuntu Docker integration | User enabled it; Ubuntu reaches Engine 29.7.2 and the exact prepared image |
| Clean-verifier controls | `rich_3894`: unchanged 1 failed / 41 passed / 4 skipped; reference 42 passed / 4 skipped |
| Model endpoint | Approved prefetch/eager compatibility profile starts at 32K; parsed tool call and synthetic result consumption pass |
| Single neutral smoke | Timed out after four-minute agent cap; zero completed tool calls, no patch; not a coding-capability verdict |

The baseline is staged at `submissions/e0-neutral` in this Windows workspace. The two Linux environments live under `/home/raydestar/gemma4-recon`. Large official assets remain on Windows and are accessed through `/mnt/c`; they were not duplicated into WSL.

## Explicit local compatibility profile

The supplied wheels do **not** resolve as one environment:

- Google ADK 1.36.1 requires Starlette `<1`; supplied prometheus-fastapi-instrumentator 8.1.0 requires `>=1`. Separate harness and inference processes avoid this conflict (installed Starlette 0.52.1 and 1.7.0 respectively).
- Supplied xgrammar 0.2.5.post1 requires Transformers `<5`, conflicting with supplied Transformers 5.13.1. The user approved upstream **xgrammar 0.2.8** in **`inference-local-compat-v1`**. Its metadata accepts the official Transformers version and vLLM's declared xgrammar range.

Primary versions retained: swegemma 0.2.7, adk-submission 0.2.11, adk-eval-core 0.1.0, Google ADK 1.36.1, Google GenAI 2.11.0, vLLM 0.19.1, Transformers 5.13.1, compressed-tensors 0.15.0.1, torch 2.10.0. No model change, wheel-metadata alteration, or forced dependency bypass was used. Ordinary transitive dependencies absent from the supplied wheelhouse came from the package index and are recorded in the resolutions/freezes.

This is **not an exact copy of the supplied wheel set**, and import success does not prove runtime compatibility. Any eventual result must retain the profile label. Failed all-in-one and strict-inference resolution logs remain available.

**Additional runtime exception, explicitly approved by the user:** `prefetch_compat_launcher.py` applies a process-local integer-byte-accounting correction to vLLM's alternative offloader. It leaves installed files, the official wheel, model and safety assertions unchanged. Serving uses prefetch of one layer per two and eager execution; the originally proposed legacy 8 GiB offload path fails. Six CPU dtype checks and the real endpoint tool round trip pass. This serving profile is separately labeled and is not hosted numerical/timing parity. Full evidence: `RUNTIME_QUALIFICATION.md`.

## Evidence retained

All paths below are relative to this workspace; generated evidence and restricted assets are ignored by Git.

- `official/setup/harness-validation.json`: actual package versions, compilation result and baseline YAML hashes.
- `official/setup/inference-validation.json`: approved profile, package versions, successful parser imports and CLI flags.
- `official/setup/inference-cli-help.log`: full installed CLI help.
- `official/setup/sandbox-validation.json`: image identity, tool versions and installed Python package freeze.
- `official/setup/environment-inputs.json`: dependency roots and explicit user-approved exception.
- `official/setup/harness.requirements.txt` and `inference-local-compat.requirements.txt`: resolved requirements; accompanying `.freeze.txt` files record installation.
- `official/setup/*-resolve.log` and `*-install.log`: failure/success evidence.

Resolved requirement SHA-256 values:

```text
harness:                2d597548b90b86cea44d087730b007fb1c8b39719dae03ba0acf454b17f8b0a0
inference-local-compat: 22aadfa6826746a7c456bf09d050d757637d84650653472bd7d4341f4a2669ce
```

These files pin versions and local wheel paths, but are not portable fully hash-locked offline bundles. Re-resolving later can change transitive selections; do not do so inside a frozen experiment.

Sandbox image ID:

```text
sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6
```

Canary versions: Python 3.13.15, Git 2.47.3, pytest 9.1.1. The official Dockerfile has mutable upstream dependencies; preserve this image identity when comparing runs. Repository setup, test collection and clean verification subsequently passed the unchanged/reference controls and the fast-profile smoke on `rich_3894`; other task environments remain unqualified.

## Runtime follow-through

1. **Integration resolved.** The user enabled Ubuntu-22.04 integration; the subsequent Linux client/socket/image checks pass. The agent did not initiate a Docker/WSL/PC restart.
2. **Capacity is partially measured.** Three separately recorded configurations were attempted. Two legacy-offload profiles failed; the approved prefetch/eager profile reached readiness and completed the endpoint check. No context reduction or model switch was made.
3. **The original CT profile is too slow locally.** Its neutral attempt timed out before the first model response completed, with no tools or patch. Server windows showed about 1–1.4 generated tokens/second. The separately authorized fast stand-in below later passed one task; it does not establish CT/hosted parity or rescue that original result.

Read-only integration/image check from PowerShell after the user applies the setting:

```powershell
wsl.exe -d Ubuntu-22.04 -- bash -lc 'test -S /var/run/docker.sock && docker version && docker image inspect swebench-sandbox:recon --format "{{.Id}}"'
```

The final host check observed two running Docker containers, C: free space about 193.6 GiB, and 1,975 MiB GPU memory in use. These are point-in-time readings, not permission to interrupt jobs or consume the GPU. The container count changed during work; no pre-existing container was stopped or restarted by this task.

**Not done:** broad benchmark campaign, training, submission packaging/upload, or cloud provisioning. Final checks confirm all trial server processes, the port-8000 listener and this task's sandbox container are gone; GPU memory returned near 1 GiB. Installed vLLM source remains unchanged. Other jobs were not stopped by this task. No user-data cleanup or pruning was performed.

Exact commands and qualification boundaries are in `BOOTSTRAP.md`; live-runtime evidence is in `RUNTIME_QUALIFICATION.md`; the broader findings and experiment design remain in `COMPETITION_RECON.md`.

## Authorized fast local stand-in follow-up

The user subsequently authorized a same-architecture quant and set a 50 decode-token/s target. Google's 31B QAT Q4_0 GGUF and upstream llama.cpp b11146 Windows CUDA 12.4 are installed project-locally with verified hashes. The matching official QAT assistant was converted locally to Q4_0. No LM Studio models/settings, original CT weights, installed vLLM source or existing environment dependencies changed.

The plain profile measures about 38–41 tok/s. The opt-in matching-assistant profile measures 95–111 tok/s on three natural coding continuations, passing both parsed tool checks and the speed target. Exact output-token parity fails, so this is **local prototyping infrastructure, not a competition-equivalent baseline**. Both profiles keep 32K configured context; the speed experiment itself tested prompts only through 4K. See `SPEED_QUALIFICATION.md` for the frozen measurements.

The subsequent single official CLI smoke now **passes**: unchanged neutral agent, `rich_3894`, 173.12 seconds, explicit 1,125-byte patch submission, 42 clean-verifier tests passed and four skipped. Real authenticated Windows-to-WSL routing, offline Docker tools and resource cleanup are demonstrated. One 16,384-token repetitive response consumed 86.8% of completion tokens before the organizer's existing nudge recovered submission. Backend min-p 0.05 is a known local sampling difference. These limits and all receipts are documented in `GGUF_SMOKE_QUALIFICATION.md`; no general-quality or agent-improvement claim follows from one public task. All owned servers/listeners/helpers are stopped, the temporary image alias was removed, and the original image and unrelated workload were preserved. No further inference was started.
