# Gemma 4 competition bootstrap — pinned reconnaissance recipe

Prepared 25 September 2026 for `C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp`.

## Read this boundary first

**Executed:** official artifact acquisition/inspection, isolated Linux installation, real baseline compilation, sandbox build/canary, Ubuntu Docker integration verification, the frozen smoke task's clean-verifier controls, and bounded model-startup trials. Initial serving profiles failed; a user-approved process-local prefetch compatibility wrapper reached readiness. See `RUNTIME_QUALIFICATION.md` for actual endpoint/agent results and boundaries; `SETUP_STATUS.md` retains installation evidence. No broad benchmark, training, package upload or cloud purchase was performed.

Kaggle signup, rule acceptance and official CLI OAuth are complete. The user enabled Docker Desktop integration; Ubuntu now reaches the daemon and the exact prepared image. The unchanged/reference verifier pair passed qualification on `rich_3894`. Broader runtime qualification is not implied. Other Docker containers may be active; recheck workloads before each hot run and do not restart the daemon automatically.

Do not run the model alongside another GPU campaign without choosing a safe window. Do not restart Docker/WSL while other work is active. Do not run the complete development set yet. The butler has brought a checklist, not a starting pistol.

## 1. Human prerequisites and workstation check

1. **Completed on this workstation:** sign in to [Kaggle](https://www.kaggle.com/competitions/gemma-4-developer-agent), choose **Join Competition**, read and accept the rules. This is a human agreement; a public notebook is not a substitute for access.
2. **Completed by the user:** Docker Desktop **Settings → Resources → WSL Integration → Ubuntu-22.04**. If integration is lost later, restore it only when existing jobs are safe. No agent-initiated Docker/WSL/PC restart was performed.

PowerShell, read-only:

```powershell
$ReconRoot = 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp'
Set-Location -LiteralPath $ReconRoot
wsl.exe --list --verbose
docker.exe version
nvidia-smi.exe --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu --format=csv
wsl.exe -d Ubuntu-22.04 -- bash -lc 'docker version && test -S /var/run/docker.sock'
```

This initially failed because Ubuntu had no Docker socket; it passed after the user enabled integration. Ubuntu reports Docker Desktop 4.90.0 / Engine 29.7.2 and sees the pinned sandbox image. No PC reboot was required by the setup performed here. No `wsl --shutdown`, service restart or Docker reset is part of this recipe.

Open a dedicated WSL shell:

```powershell
wsl.exe -d Ubuntu-22.04
```

## 2. Create two isolated Linux environments

The remaining commands are **Bash inside Ubuntu**, not PowerShell, unless marked otherwise. Use the same shell so exported paths persist. Environments and a project-specific Python/cache live on WSL's Linux filesystem; large already-downloaded files remain on Windows.

**Do not install all 41 supplied wheels into one environment.** That attempted resolution failed: Google ADK 1.36.1 requires Starlette `<1`, while the supplied prometheus-fastapi-instrumentator 8.1.0 requires Starlette `>=1`. Separate HTTP-connected harness and inference processes resolve that conflict. The strict inference resolution then failed because supplied xgrammar 0.2.5.post1 requires Transformers `<5`, while the official stack pins 5.13.1.

The user approved **`inference-local-compat-v1`**, replacing only the supplied xgrammar pin with upstream **0.2.8**. Its declared requirements accept Transformers 5.13.1 and satisfy vLLM's xgrammar range. The official model, vLLM 0.19.1, Transformers 5.13.1, compressed-tensors 0.15.0.1 and harness remain unchanged. This is a documented local compatibility profile, not an exact reproduction of the supplied wheel set. No dependency metadata was falsified and no `--no-deps` bypass was used.

```bash
set -euo pipefail
export RECON_WIN='/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp'
export RECON_RUN='/home/raydestar/gemma4-recon'
export UV='/home/raydestar/.local/bin/uv'
test -x "$UV"
export RECON_HARNESS="$RECON_RUN/.venv-harness"
export RECON_INFERENCE="$RECON_RUN/.venv-inference-local-compat"
```

Both environments are **already installed** on this workstation using project-managed CPython **3.12.14** and uv 0.12.7. On subsequent shells, repeat only the exports/activation and the checks below. Empty `.venv` and `.venv-inference` directories are failed-resolution probes, not working environments; they were retained, not silently replaced.

To reproduce installation on this same workstation layout, after obtaining the wheelhouse in section 4, the helper generates direct references to the supplied wheels and resolves only each role's dependency closure. It creates project-local Python/environments if absent and never starts a model, service, or task:

```bash
bash "$RECON_WIN/official/probes/setup_environment.sh" resolve harness
bash "$RECON_WIN/official/probes/setup_environment.sh" install harness
bash "$RECON_WIN/official/probes/setup_environment.sh" resolve inference-local-compat
bash "$RECON_WIN/official/probes/setup_environment.sh" install inference-local-compat
```

**Do not re-resolve an established experiment environment.** The `resolve` steps above can select newer unprovided transitive packages and overwrite their generated resolution receipts. For the current resolved package set, reuse the existing `official/setup/<role>.requirements.txt` with only the `install` step. These are version-pinned resolution files with direct local references, not portable hash-locked offline bundles. uv's short `wheelhouse`/`setup` symlinks avoid its observed constraint-path parsing failure on this Windows directory's spaces.

The installed harness contains **174 packages** (Starlette 0.52.1); inference contains **179** (Starlette 1.7.0). Both use torch 2.10.0. Retained evidence: `official/setup/environment-inputs.json`, each role's `.requirements.txt`, `.freeze.txt`, and resolution/install logs. Failed all-in-one/strict-inference logs are retained separately. Kaggle authentication continues to use the existing Windows CLI; no Linux credential copy was needed.

Checks that do not load the model:

```bash
cd "$RECON_RUN"
source "$RECON_HARNESS/bin/activate"
python --version
"$UV" pip check --python "$RECON_HARNESS/bin/python"
"$UV" pip check --python "$RECON_INFERENCE/bin/python"
"$RECON_HARNESS/bin/swegemma" eval --help
"$RECON_HARNESS/bin/python" "$RECON_WIN/official/probes/verify_setup.py"
"$RECON_INFERENCE/bin/python" "$RECON_WIN/official/probes/verify_inference.py"
```

The harness probe compiles the already-staged six-tool agent with inert tool bindings. The inference probe checks installed versions, imports xgrammar and both Gemma parsers, and checks serving flags through CLI help. Neither is an inference or behavioral-parser round-trip test. Stop on a failure; do not speculatively upgrade the official packages.

These are Linux wheels. Native Windows inference with this wheel is not the fidelity route. Host Python 3.12 and the official task container's Python 3.13 are intentionally separate.

## 3. Obtain the official competition files

The CLI's current authentication instructions are in the [official Kaggle CLI repository](https://github.com/Kaggle/kaggle-cli/blob/main/docs/README.md). The user completed OAuth for the project-local **Windows** Kaggle 2.2.4 CLI as `raydestar`. Credentials are handled by the CLI, not this repository. Do not paste tokens into chat or copy private credential files into the workspace.

On 25 September, both the authenticated browser bulk-ZIP route and CLI `DownloadDataFiles` endpoint returned **404**. File listing and individual downloads worked. The acquisition helper paginates the official listing, preserves each relative path, downloads at most four files concurrently, checks sizes and records SHA-256 hashes. It performs no submission or account mutation.

**PowerShell, existing workstation:**

```powershell
Set-Location -LiteralPath 'C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp'
.venv-kaggle\Scripts\kaggle.exe --version
.venv-kaggle\Scripts\python.exe official/probes/acquire_competition.py --list-only
.venv-kaggle\Scripts\python.exe official/probes/acquire_competition.py
```

The second acquisition command revalidates cached hashes and downloads only missing/changed files. It writes `official/competition/acquisition-manifest.json`, `acquisition-receipt.json` and `acquisition-failures.json`. The observed bundle has **524 files, 22,416,766,904 bytes**. Pin the receipt before experiments; a changed remote listing is a new data revision.

CPU-only audit commands, using this workstation's Python with NumPy, NetworkX, Pydantic and PyYAML already available:

```powershell
& 'C:\Users\Ayric\AppData\Local\Programs\Python\Python312\python.exe' official/probes/verify_contract.py
& 'C:\Users\Ayric\AppData\Local\Programs\Python\Python312\python.exe' official/probes/audit_bundle.py
```

Both passed. The second checks all graph/embedding headers and four hash-selected snapshot ASTs, records a real-data retrieval check and freezes `experiment-split-v1.json` (24 screen / 24 confirmation / one HTTPX sentinel). Its SHA-256 is `171718c96da2eeb634b6e0a8396e371753e2061fba310ec5495f7980f1e30559`. It refuses to replace a changed frozen split. These are static/source-level probes, not task solves; they emit no issue text or reference/test patches.

**Bash, reuse those files from WSL:**

```bash
export RECON_DATA="$RECON_WIN/official/competition"
test -f "$RECON_DATA/acquisition-receipt.json"
find "$RECON_DATA" -maxdepth 4 -type f \( -name 'HARNESS_README.md' -o -name 'tasks.jsonl' -o -name 'Dockerfile*' -o -name 'agent.yaml' \) -print
```

A 401/403 is a stop condition: verify CLI login and browser rule acceptance. Do not search for an unauthorized mirror. On a fresh Linux machine, install Kaggle 2.2.4, complete `kaggle auth login` there, then run `python "$RECON_WIN/official/probes/acquire_competition.py" --root "$RECON_RUN/competition"` and set `RECON_DATA` to that directory. Windows OAuth is not assumed to authorize the separate Linux client.

The published layout places `tasks.jsonl`, snapshots, graphs, embeddings and wheels in the competition bundle. Bind the directory **actually containing** `tasks.jsonl`; this guarded default assumes no enclosing folder:

```bash
test -f "$RECON_DATA/tasks.jsonl"
test -d "$RECON_DATA/snapshots"
find "$RECON_DATA" -maxdepth 4 -type f -name 'HARNESS_README.md' -print
find "$RECON_DATA" -maxdepth 4 -type f -path '*/sample_submission/*' -print
```

If nested, change `RECON_DATA` to the observed directory and repeat the checks. Read the **entire** `HARNESS_README.md`, the sample `agent.yaml`, any included files, `eval_config.yaml`, and the Dockerfile before proceeding. Record their hashes and differences from the public wheels. Do not silently replace the pinned release with a newer file: either reconcile the mismatch or establish a new versioned baseline.

### Build the inspected official task sandbox

`docker/Dockerfile.sandbox` starts from `python:3.13-slim`, installs Git, patch, protobuf-compiler, pigz, pytest and packaging support, and copies `imp.py` and `telnetlib.py` from its build-context root. Therefore **the build context is the `docker` directory**, not the competition root. Task wheels remain in the sibling competition `wheels/` directory; the released harness stages their dependencies separately. The image does not install ripgrep.

**Already built through the functioning Windows Docker client**, without restarting Docker or changing existing containers:

```powershell
docker.exe build --file official/competition/docker/Dockerfile.sandbox --tag swebench-sandbox:recon --progress plain official/competition/docker
docker.exe image inspect swebench-sandbox:recon --format '{{.Id}}'
docker.exe run --rm --name gemma4-recon-image-check --network none --memory 512m --cpus 1 --entrypoint /bin/bash swebench-sandbox:recon -lc 'python3 --version; git --version; python3 -m pytest --version'
```

Observed image ID: `sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6`. The auto-removed canary reported Python 3.13.15, Git 2.47.3 and pytest 9.1.1. This checks the base image tools, not repository setup or a task's test suite.

Once Docker integration is available, WSL should reach this **same daemon/image**. Check image identity before building anything again. For a future rebuild only, when workloads permit:

```bash
export RECON_IMAGE='swebench-sandbox:recon'
docker build --file "$RECON_DATA/docker/Dockerfile.sandbox" \
  --tag "$RECON_IMAGE" "$RECON_DATA/docker"
docker image inspect "$RECON_IMAGE" --format '{{.Id}}'
docker run --rm --network none --memory 4g --cpus 2 --entrypoint /bin/bash "$RECON_IMAGE" -lc 'python3 --version; git --version; python3 -m pytest --version'
```

The build needs network access for its official apt/pip steps; the diagnostic task container has none. Record the image ID and package freeze: the official Dockerfile's base tag and most apt/pip dependencies are mutable, so the file hash alone does not pin a reproducible image. `Dockerfile.public` additionally has `COPY wheels/ /wheels/` and needs a different staged context containing both compatibility modules and wheels; do not substitute it with the command above. Only `Dockerfile.sandbox` was built.

## 4. Official wheelhouse and model acquisition / reuse

Both are **already downloaded** in this workspace. Reuse them. For a fresh checkout only, these are the public endpoints used during reconnaissance:

```bash
test ! -e "$RECON_WIN/official/gemma-4-developer-agent-wheelhouse.zip"
mkdir -p "$RECON_WIN/official"
curl --fail --location --retry 3 \
  'https://www.kaggle.com/api/v1/datasets/download/metric/gemma-4-developer-agent-wheelhouse' \
  --output "$RECON_WIN/official/gemma-4-developer-agent-wheelhouse.zip"
python -m zipfile -e "$RECON_WIN/official/gemma-4-developer-agent-wheelhouse.zip" "$RECON_WIN/official/wheelhouse"
```

The dataset URL is not version-pinned; compare its hash to the inventory. A new hash requires inspecting the new release, not calling it the same environment. On this workstation the `test ! -e` guard should stop this block because the file is present.

For model version 2, also only if absent:

```bash
export RECON_ARCHIVE="$RECON_WIN/official/model/gemma-4-other-gemma-4-31b-it-qat-w4a16-ct-v2.tar.gz"
test ! -e "$RECON_ARCHIVE"
mkdir -p "$RECON_WIN/official/model"
curl --fail --location --retry 3 \
  'https://www.kaggle.com/api/v1/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2/download' \
  --output "$RECON_ARCHIVE"
test ! -e "$RECON_WIN/official/model/weights-v2"
mkdir -p "$RECON_WIN/official/model/weights-v2"
tar -xzf "$RECON_ARCHIVE" -C "$RECON_WIN/official/model/weights-v2"
```

Read the [official model card and license](https://www.kaggle.com/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct) before use. On the existing workspace, skip both acquisition blocks and validate the retained bytes instead:

```bash
export RECON_MODEL="$RECON_WIN/official/model/weights-v2"
python - <<'PY'
import hashlib
import os
from pathlib import Path

root = Path(os.environ['RECON_WIN']) / 'official'
expected = {
    'gemma-4-developer-agent-wheelhouse.zip': 'bd38a059933bf17d5b3e0b3c7140fee2b50bf75255fc27c5a539548595f24a09',
    'model/gemma-4-other-gemma-4-31b-it-qat-w4a16-ct-v2.tar.gz': '38f582f7f2c80323add914ccda760502c9464ca41ea158f44f66db8b9856f482',
}
for name, wanted in expected.items():
    with (root / name).open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != wanted:
        raise SystemExit(f'Hash mismatch: {name}; freeze a new inventory before use.')
    print(f'{name}: SHA-256 verified')
for name in ('model.safetensors', 'config.json', 'tokenizer.json', 'chat_template.jinja'):
    if not (Path(os.environ['RECON_MODEL']) / name).is_file():
        raise SystemExit(f'Missing model component: {name}')
print('The bottles match the manifest. This does not prove they fit the GPU.')
PY
```

This reads about 20 GB again. The model archive and expanded model together occupy roughly 40 GiB; neither was removed. Do not accidentally add these or the restricted data to Git. The workspace `.gitignore` excludes downloaded `official` artifacts while preserving the small probe script.

## 5. Launch inference — labeled local compatibility profile

**The original `--cpu-offload-gb 8` recipe is now known to fail on this stack.** Default compilation fails in the offloader's `state_dict()` path; adding `--enforce-eager` gets farther but hits the explicit input-batch/CPU-offload safety guard. Do not remove that guard or repeat these failed launches without a new reason. Evidence and exact errors are in `RUNTIME_QUALIFICATION.md`.

The user approved a second, narrow local compatibility exception: process-local integer byte accounting in vLLM's alternative prefetch offloader. The launcher below preserves installed packages and official artifacts, passes six CPU dtype checks, and applies the same wrapper in spawned engine processes. Prefetch/eager serving reached readiness with 32K context; see the runtime receipt for request/smoke outcomes. This is **not established numerical/timing parity with the hosted scorer**.

Use a dedicated foreground WSL terminal with the same path exports, explicitly using the **inference-local-compat** executable rather than the harness environment. Keep port 8000 loopback-only. First check available GPU memory and ensure no other GPU work needs the capacity:

```bash
nvidia-smi
"$RECON_INFERENCE/bin/python" "$RECON_WIN/official/probes/prefetch_compat_launcher.py" serve "$RECON_MODEL" \
  --served-model-name gemma-4-31b-it-qat-w4a16-ct \
  --host 127.0.0.1 \
  --port 8000 \
  --tensor-parallel-size 1 \
  --max-model-len 32768 \
  --max-num-seqs 1 \
  --gpu-memory-utilization 0.90 \
  --enforce-eager \
  --cpu-offload-gb 0 \
  --offload-backend prefetch \
  --offload-group-size 2 \
  --offload-num-in-group 1 \
  --offload-prefetch-step 1 \
  --enable-auto-tool-choice \
  --tool-call-parser gemma4 \
  --reasoning-parser gemma4 \
  --chat-template "$RECON_MODEL/chat_template.jinja" \
  --limit-mm-per-prompt '{"image":0}' \
  2>&1 | tee "$RECON_RUN/vllm-capacity-trial.log"
```

Disabling image requests is not proof that every vision tensor is omitted: observed logs still profile video. The prefetch profile offloads 30 of 60 layers, reporting 8.4550 GB saved and a 0.3809 GB staging buffer. It is not the same mechanism as the rejected legacy 8 GiB flag. CPU transfers can substantially slow decode. If allocation fails, preserve the error and stop. Do not silently cut context/output length; a smaller-context diagnostic is a separately labeled configuration.

For an initial cloud alternative, choose one 48 GB CUDA GPU and use the unwrapped official vLLM CLI **without any offload flags or the local prefetch wrapper**; this is a practical capacity recommendation, not a measured minimum. The official README documents hosted 4× L4 with `--tensor-parallel-size 4`, memory utilization 0.80, context 32768, Gemma 4 tool/reasoning parsers, thinking enabled, and LoRA capacity 8/rank 128. One offloaded 4090 is not a timing-equivalent replacement. No cloud host was purchased or provisioned. Keep the service private, use an SSH tunnel for remote access, and obtain the current provider price before estimating cost.

Stop the foreground process with Ctrl+C after the bounded trial. Do not leave an unmeasured inference server running unattended.

For an explicitly authorized repeat of the bounded endpoint qualification, the helper used here records source/config hashes, commands, responses and startup GPU samples and shuts down its own process group:

```bash
"$RECON_HARNESS/bin/python" "$RECON_WIN/official/probes/capacity_trial.py" \
  --enforce-eager --prefetch-local-patch
```

The completed run used this same command plus `--smoke --controls-receipt "$RECON_WIN/runs/verifier-controls-20260925T165644996855Z/receipt.json"`. Its endpoint passed, but its single neutral smoke timed out after four minutes with no completed tool calls or patch. Do not repeat unchanged settings expecting a different feasibility result; choose and freeze the next serving candidate first. The helper caps startup at 600 seconds and each endpoint request at 180 seconds. Optional smoke is bounded separately and never runs the full task set.

## 6. Validate the endpoint and tool-call round trip

In a second WSL terminal, repeat the path exports and activate **`.venv-harness`**. The request below uses the exact permitted alias and the actual tool argument shape. It **does not execute a model-generated command**: it supplies a synthetic result to test the API/template/parser round trip.

```bash
export MODEL_PROXY_URL='http://127.0.0.1:8000/v1'
export MODEL_PROXY_API_KEY='EMPTY'
curl --fail --silent --show-error "$MODEL_PROXY_URL/models"
python - <<'PY'
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

model = 'gemma-4-31b-it-qat-w4a16-ct'
base = os.environ['MODEL_PROXY_URL'].rstrip('/')
stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
out = Path(os.environ['RECON_RUN']) / 'endpoint-checks' / stamp
out.mkdir(parents=True, exist_ok=False)
messages = [{'role': 'user', 'content': 'Call run_command with command exactly printf harness-ok. After receiving its result, report the stdout and stop.'}]
tool = {
    'type': 'function',
    'function': {
        'name': 'run_command',
        'description': 'Execute a shell command in a repository sandbox.',
        'parameters': {
            'type': 'object',
            'properties': {'command': {'type': 'string'}},
            'required': ['command'],
            'additionalProperties': False,
        },
    },
}

def request(turn: int) -> dict:
    body = {
        'model': model, 'messages': messages, 'tools': [tool],
        'tool_choice': 'auto', 'temperature': 0.0, 'max_tokens': 1024,
        'chat_template_kwargs': {'enable_thinking': False},
    }
    (out / f'request-{turn}.json').write_text(json.dumps(body, indent=2))
    req = urllib.request.Request(
        base + '/chat/completions', data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer EMPTY'},
    )
    started = time.perf_counter()
    with urllib.request.urlopen(req, timeout=180) as response:
        result = json.load(response)
    elapsed = time.perf_counter() - started
    (out / f'response-{turn}.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({'turn': turn, 'elapsed_seconds': elapsed, 'usage': result.get('usage')}))
    return result

first = request(1)
message = first['choices'][0]['message']
calls = message.get('tool_calls') or []
if len(calls) != 1 or calls[0]['function']['name'] != 'run_command':
    raise SystemExit('Expected exactly one parsed run_command call; inspect receipt.')
if json.loads(calls[0]['function']['arguments']) != {'command': 'printf harness-ok'}:
    raise SystemExit('Unexpected tool arguments; inspect receipt, do not execute them.')
messages.append({'role': 'assistant', 'content': message.get('content'), 'tool_calls': calls})
messages.append({
    'role': 'tool', 'tool_call_id': calls[0]['id'],
    'content': json.dumps({'status': 'ok', 'stdout': 'harness-ok', 'stderr': '', 'exit_code': 0}),
})
second = request(2)
answer = second['choices'][0]['message']
if answer.get('tool_calls') or 'harness-ok' not in (answer.get('content') or ''):
    raise SystemExit('Tool-result consumption check failed; inspect receipt.')
print(f'Tool-envelope round trip passed. Receipt: {out}')
print('The bell works; the kitchen has not yet cooked a repair.')
PY
```

This qualifies only a short direct API request. The first harness smoke must separately verify the ADK/LiteLLM request path, actual thinking setting, long-context capacity and tool execution. Total tokens divided by total latency is **not** decode throughput: measure streaming time-to-first-token and decode duration separately if reporting tokens/sec. Retain GPU-memory and server logs with the receipt.

`MODEL_PROXY_URL` and `MODEL_PROXY_API_KEY` have precedence over `LITELLM_API_BASE`, `LOCAL_INFERENCE_URL` and `OPENAI_BASE_URL` in the released registry. Pinning these two in the dedicated shell prevents an unrelated configured endpoint from silently taking precedence. Do not print actual remote credentials.

## 7. Stage a transparent minimal baseline

This is a source-derived **near-official** baseline, deliberately simpler than the now-inspected official sample. That sample has nine tools, an analyzer AgentTool, two layer-0 rank-4 adapters, and 1-minute/10-tool caps. This baseline has one agent, six ordinary tools, no adapter, no children and no skill. The organizer already adds a verification instruction; E2 tests an explicit post-final-edit result checkpoint, not the invention of a test requirement.

The baseline is **already staged and successfully compiled** at the Windows workspace's `submissions/e0-neutral` (accessible from WSL). Reuse it:

```bash
export RECON_SUBMISSION="$RECON_WIN/submissions/e0-neutral"
test -f "$RECON_SUBMISSION/agent.yaml"
"$RECON_HARNESS/bin/python" "$RECON_WIN/official/probes/verify_setup.py"
```

For a fresh checkout only, the following creates that baseline and refuses to replace an existing directory. Skip creation on this workstation:

```bash
python - <<'PY'
import os
from pathlib import Path
import yaml

root = Path(os.environ['RECON_SUBMISSION'])
root.mkdir(parents=True, exist_ok=False)
agent = {
    'agent_class': 'LlmAgent',
    'name': 'baseline',
    'model': 'gemma-4-31b-it-qat-w4a16-ct',
    'instruction': 'Resolve the supplied repository issue. Make the necessary code changes, then call submit_patch.',
    'tools': ['run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch'],
    'generate_content_config': {
        'temperature': 0.2,
        'top_p': 0.95,
        'top_k': 64,
        'max_output_tokens': 16384,
        'thinking_config': {'include_thoughts': True},
    },
}
budget = {'timeout_seconds': 60, 'max_tool_calls': 60, 'max_time_minutes': 4, 'max_turns': 40}
for name, value in [('agent.yaml', agent), ('eval_config.yaml', {'evaluation': budget})]:
    with (root / name).open('x', encoding='utf-8') as stream:
        yaml.safe_dump(value, stream, sort_keys=False)
print(f'Neutral baseline staged at {root}; no committee has been appointed.')
PY
python - <<'PY'
import os
from types import SimpleNamespace
from adk_submission import compile_submission
from swegemma.config import build_submission_limits
from swegemma.models.registry import setup_gemma_model_registry
from swegemma.tools import create_tools

limits, generation = build_submission_limits()
agent = compile_submission(
    submission_dir=os.environ['RECON_SUBMISSION'],
    tool_registry=create_tools(SimpleNamespace()),
    model_registry=setup_gemma_model_registry(
        api_base='http://127.0.0.1:8000/v1', api_key='local-unused',
        served_model='gemma-4-31b-it-qat-w4a16-ct',
    ),
    limits=limits,
    generation_constraints=generation,
)
print(f'Compiled {agent.name}: {type(agent).__name__}')
print('Compilation only: dummy-bound tools were not executed.')
PY
```

The dummy context is for tool binding/compilation only; the official runner supplies the real sandbox context later. Do not call those dummy-bound tools. `include_thoughts: true` explicitly enables thinking through the submission bridge; numeric thinking budgets and YAML seed are omitted because the released conversion path does not forward them as effective controls. Organizer defaults may still populate a numeric budget internally. Verify the actual request rather than reading that field as a cutoff.

These four budget values are provisional qualification caps, not competitive tuning. Hosted `eval_config.yaml` requires the **`evaluation:`** mapping and is read by the hosted wrapper; **the local CLI does not read it**. The smoke command below passes matching flags explicitly. The README's default-budget table conflicts with staff's unlimited-hosted-default clarification; explicit values avoid relying on either default claim.

## 8. One issue: verifier controls, then agent smoke

Select by SHA-256 of task ID without printing or examining solution patches. On this acquired revision it selects **`rich_3894`**. This freezes the smoke issue before seeing an outcome:

```bash
export RECON_SMOKE_TASK="$(python - <<'PY'
import hashlib
import os
from pathlib import Path
from swegemma.models import load_tasks

tasks = load_tasks(Path(os.environ['RECON_DATA']) / 'tasks.jsonl')
if not tasks:
    raise SystemExit('No tasks found; inspect official layout/schema.')
task = min(tasks, key=lambda item: hashlib.sha256(item.instance_id.encode()).digest())
print(task.instance_id)
PY
)"
test -n "$RECON_SMOKE_TASK"
printf '%s\n' "$RECON_SMOKE_TASK"
```

First run both clean-verifier controls with the actual released `verify_task` function. No model request is made. Reference patches remain evaluator-side and are not printed or placed in the agent's sandbox input. The control result directory contains reference-derived patches/logs: keep it private and out of model-visible inputs.

**Already qualified on this exact revision/image:** unchanged = 1 failed, 41 passed, 4 skipped; reference = 42 passed, 4 skipped. Receipts: `runs/verifier-controls-20260925T165644996855Z`. There is no need to rerun unchanged inputs merely to continue the smoke. The reusable executable is `official/probes/verifier_controls.py`; it checks the task and image identities before running.

```bash
python - <<'PY'
import asyncio
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from adk_submission import ModelRegistry
from swegemma.config import EvalConfig
from swegemma.deduplication import resolve_task_snapshot_paths
from swegemma.evaluate import Evaluator
from swegemma.harness.verification import verify_task
from swegemma.models import EvaluationResult, load_tasks
from swegemma.results import save_results

async def main() -> None:
    data = Path(os.environ['RECON_DATA'])
    tasks = load_tasks(data / 'tasks.jsonl')
    task = next(item for item in tasks if item.instance_id == os.environ['RECON_SMOKE_TASK'])
    if not task.patch.strip() or not task.test_patch.strip():
        raise SystemExit('Public reference/test patch missing. Reconcile official files; do not invent a control.')
    snapshot, base, delta = resolve_task_snapshot_paths(data / 'snapshots', task.instance_id, task.repo)
    if not snapshot.is_file():
        raise SystemExit(f'Missing snapshot: {snapshot}')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    control_root = Path(os.environ['RECON_RUN']) / 'results' / f'verifier-controls-{stamp}'
    observed = {}
    for label, patch in [('unchanged', ''), ('reference', task.patch)]:
        output = control_root / label
        config = EvalConfig(
            tasks_path=data / 'tasks.jsonl', snapshots_dir=data / 'snapshots',
            results_dir=output, submission_dir=Path(os.environ['RECON_SUBMISSION']),
            models=ModelRegistry(), image=os.environ['RECON_IMAGE'], sandbox='docker',
            timeout_seconds=60, max_time_minutes=4, max_tool_calls=60, max_turns=40,
            concurrency=1, display_mode='quiet',
        )
        evaluator = Evaluator(config)
        result = await verify_task(
            evaluator.docker, config, task, snapshot,
            base_snapshot_path=base, patch_path=delta, agent_patch=patch,
            start_time=time.perf_counter(),
        )
        save_results(EvaluationResult(task_results=[result]), output)
        observed[label] = result.resolved
        print(f'{label}: resolved={result.resolved}, test_exit_code={result.test_exit_code}, error={result.error}')
    print(f'Control receipts: {control_root}')
    if observed != {'unchanged': False, 'reference': True}:
        raise SystemExit('Qualification failed. Diagnose the task/environment before optimizing an agent.')
    print('Expected fail/pass controls observed; inspect logs for genuine tests, not setup errors.')

asyncio.run(main())
PY
```

A false unchanged result caused by setup failure is **not** a valid negative control. Inspect its test log and confirm the intended behavioral test actually failed. Likewise inspect reference test counts. These controls exercise the public clean verifier, not secret tasks or a claim of perfect hosted parity.

For an official CLI-only unchanged control, `--skip-agent-patch` bypasses agent execution in swegemma 0.2.7; it does not merely discard an already-generated patch. The direct function above is used so both reference and unchanged controls share an explicit path.

Now one agent attempt, with the endpoint running and controls qualified:

```bash
export RECON_RESULT="$RECON_RUN/results/e0-smoke-$(date -u +%Y%m%dT%H%M%SZ)"
test ! -e "$RECON_RESULT"
mkdir -p "$RECON_RESULT"
swegemma eval \
  --tasks "$RECON_DATA/tasks.jsonl" \
  --snapshots-dir "$RECON_DATA/snapshots" \
  --submission-dir "$RECON_SUBMISSION" \
  --results-dir "$RECON_RESULT" \
  --image "$RECON_IMAGE" \
  --sandbox docker \
  --task-id "$RECON_SMOKE_TASK" \
  --timeout-seconds 60 \
  --max-tool-calls 60 \
  --max-time-minutes 4 \
  --max-turns 40 \
  --concurrency 1 \
  --display quiet \
  2>&1 | tee "$RECON_RESULT/console.log"
```

Do not omit `--task-id`: without a filter, the CLI runs all supplied tasks. Do not switch to the subprocess backend to paper over a Docker problem; that changes isolation. No graph tools are exposed in this baseline, but future graph arms must verify the resolved `graph_dir`/`embeddings_dir` and resource availability. Task wheels are discovered beside the task file or in its `sandbox/wheels` directory; these are not `official/wheelhouse`.

The four-minute agent cap does not cover every setup/verification operation. The smoke's total wall time may be longer; capture all phases. A slow offloaded server may make this cap impractical. Record that as a feasibility failure before changing the experimental budget.

**Hosted-parity boundary:** this CLI command is a local pipeline qualification, not an exact hosted reproduction. The README describes warm container reuse and ADK compaction/cache settings, while the released CLI leaves `reuse_containers=False`, `events_compaction_config=None` and `context_cache_config=None`. Before competitive A/B timing, use the Python API to supply `EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5)` and `ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10)` on `EvalConfig`, and explicitly choose/record the container reuse setting. Verify the resulting summarizer calls/cache behavior in the actual LiteLLM trace; configuration presence alone does not prove effective provider caching. Do not silently mix fresh-container/no-compaction local timings with pooled/compacted hosted timings.

## 9. Locate patch, logs and strict result

```bash
find "$RECON_RESULT" -maxdepth 3 -type f -print
python - <<'PY'
import json
import os
from pathlib import Path

root = Path(os.environ['RECON_RESULT'])
summary = json.loads((root / 'summary.json').read_text())
rows = [json.loads(line) for line in (root / 'task_results.jsonl').read_text().splitlines() if line.strip()]
print(json.dumps(summary, indent=2))
for row in rows:
    print(json.dumps(row, indent=2))
if len(rows) != 1 or rows[0]['instance_id'] != os.environ['RECON_SMOKE_TASK']:
    raise SystemExit('Unexpected task count/identity: qualification is incomplete.')
print('Read the verifier log before celebrating; exit code zero is an obliging butler, not a passing test.')
PY
```

Expected artifacts, with `/` in task IDs replaced by `__`:

| File | Meaning |
|---|---|
| `summary.json` | Aggregate strict resolution/errors |
| `task_results.jsonl` | Per-task resolved flag, error, test exit, duration, model/tool counts |
| `patches/<id>.patch` | Captured patch, when nonempty |
| `test_outputs/<id>.log` | Verifier output, when available |
| `traces/trace_<id>.json` | Session trace, when saved |
| `logs/<id>.log` | Per-task runner log, when initialized |
| `console.log` | CLI output retained by the command above |

A normal CLI exit code is not a solve. Missing files, null/absent token usage and infrastructure failure need separate labels. The released result serializer defaults some missing counters to zero: cross-check trace/provider events before interpreting zero as observed activity. Preserve one fresh directory per repeat; do not merge attempts into an existing directory.

Before the 24-task E0 screen, add the full ledger specified in `COMPETITION_RECON.md`: task/split manifest, configuration and package hashes, model/template hash, resolved environment, server flags, actual outgoing settings, separate setup/agent/verifier timings and failure evidence. This document does not pretend that the stock summary alone captures all of that telemetry.

## 10. Package a valid minimal submission without uploading

Only after compilation and smoke qualification, package the staged submission directory, never the workspace, results, model or competition data. This script uses the actual competition size/extension validator, rejects symlinks, and places `agent.yaml` at ZIP root. It produces a unique archive without overwriting an earlier attempt:

```bash
python - <<'PY'
import hashlib
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from adk_submission.discovery import validate_directory
from swegemma.config import build_submission_limits

source = Path(os.environ['RECON_SUBMISSION']).resolve()
if not (source / 'agent.yaml').is_file():
    raise SystemExit('agent.yaml must be at the package root.')
for item in source.rglob('*'):
    if item.is_symlink():
        raise SystemExit(f'Symlink forbidden: {item}')
limits, _ = build_submission_limits()
validated = validate_directory(source, limits=limits)
stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
output = Path(os.environ['RECON_RUN']) / 'packages' / stamp / 'submission.zip'
output.parent.mkdir(parents=True, exist_ok=False)
with zipfile.ZipFile(output, mode='x', compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(validated.all_files):
        relative = path.relative_to(source).as_posix()
        info = zipfile.ZipInfo(relative, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        archive.writestr(info, path.read_bytes())
with zipfile.ZipFile(output) as archive:
    if archive.testzip() is not None or 'agent.yaml' not in archive.namelist():
        raise SystemExit('Archive verification failed.')
with output.open('rb') as stream:
    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
print(f'Archive: {output}\nSHA-256: {digest}\nBytes: {output.stat().st_size}')
print('Packaged locally. The envelope has not been posted.')
PY
```

Directory validation is not full behavioral certification; retain the earlier compiler and smoke evidence. This packaging snippet is sufficient for the small baseline; a future multi-gigabyte adapter package should stream file contents rather than reading each whole file into RAM.

**No upload command is run or implied.** Uploading consumes the competition's submission allowance and should follow explicit approval and a checked runtime forecast. Inspect the ZIP member list and current rules immediately before the first submission.

## Acceptance receipt for this bootstrap

The apparatus is working only after all of these are demonstrated: authorized task bundle; official README/sample reconciled; reproducible image and dependency resolution; pinned model endpoint; parsed tool-call/result round trip; intended effective generation controls; unchanged behavioral fail and reference pass; one actual agent attempt with a captured patch or an explicitly classified empty result; strict clean-verifier outcome; reviewable trace; and a root-correct validated package.

**That full acceptance receipt is not yet complete.** Access, installed environments, agent compilation, Docker integration, sandbox identity and one-task verifier controls are established. The original CT/prefetch profile reaches readiness but times out on the smoke; the later fast GGUF profile now submits a patch that passes the clean verifier. See `RUNTIME_QUALIFICATION.md` and `GGUF_SMOKE_QUALIFICATION.md` for those separate results. Exact competition-runtime parity and a root-correct validated package remain unestablished; do not start training or a large benchmark from this document.

## Fast local quant stand-in (user-authorized follow-up)

For practical local iteration, `SPEED_QUALIFICATION.md` documents a separate Google 31B QAT Q4_0 GGUF + matching QAT assistant profile on native Windows CUDA. It reached 95–111 decode tok/s on three natural coding continuations, with 32K configured context, one sequence and parsed tool-call/result success. Exact output-token parity with plain decoding was not retained. It subsequently passed one official-harness coding smoke: `rich_3894`, 173.12 seconds, 42 tests passed and four skipped. This is **not** the official CT/vLLM baseline. Keep local results in a separate experiment ledger.

The prepared assets are already verified. To repeat only the bounded fast-profile endpoint/speed checks from workspace PowerShell:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\gguf_speed_trial.py --mtp --natural-checks
```

The speed helper requires sufficient free VRAM, binds only loopback port 8001, saves receipts, and stops its own server automatically. It does not touch LM Studio or run generated shell commands. The alias is `local-gemma4-31b-qat-q4_0-standin`; do not silently substitute it in the competition submission. Use the full speed document for acquisition, assistant conversion and paired output checks.

The separate one-task harness command is:

```powershell
.venv-kaggle\Scripts\python.exe official\probes\gguf_harness_smoke.py
```

That helper binds only the owned private WSL adapter with ephemeral authentication, exposes an explicitly recorded local routing alias, preserves the four-minute task budget, and stops its own resources. Read `GGUF_SMOKE_QUALIFICATION.md` before rerunning: the successful smoke also exposed a long repetitive response after truncated tool output and an inherited min-p sampling difference. Further speed tuning is deferred; a reliability intervention needs a separately frozen comparison, not an automatic rerun of this inspected issue.
