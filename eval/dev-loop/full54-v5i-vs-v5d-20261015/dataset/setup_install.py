# The starter notebook's install, on top of the scorer's torch / litellm versions (Kaggle bench, 2026-10-10:
# Python 3.12.13, torch 2.10.0+cu128, litellm 1.82.4, vllm 0.19.1). Colab's own Python is 3.13 (2026-10-10) and the
# wheelhouse is built for 3.12, so everything goes into a Python 3.12 venv made with uv. The task sandbox copies the
# running interpreter's site-packages paths into each task venv, so tests import from this venv too.
for k, v in {'LITELLM_LOCAL_MODEL_COST_MAP': 'True', 'TRANSFORMERS_NO_TF': '1', 'VLLM_WORKER_MULTIPROC_METHOD': 'spawn',
             'VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS': '1', 'VLLM_ENGINE_READY_TIMEOUT_S': '1200',
             'VLLM_NO_USAGE_STATS': '1', 'OTEL_SDK_DISABLED': 'true', 'PYTORCH_CUDA_ALLOC_CONF': 'expandable_segments:True'}.items():
    os.environ[k] = v
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'uv'], check=True)
# uv picks Ubuntu's python3.12, whose ensurepip lives in python3.12-venv; the harness builds a venv per task and needs it.
subprocess.run('apt-get install -y -qq python3.12-venv > /tmp/apt.log 2>&1', shell=True, check=True)
PY = '/content/py312/bin/python'
subprocess.run(['uv', 'venv', '-q', '-p', '3.12', '--seed', '--clear', '/content/py312'], check=True)  # clean on re-runs
WHEELHOUSE_DIR = K / 'datasets/metric/gemma-4-developer-agent-wheelhouse'
tmp_whl = Path('/tmp/wheelhouse')
tmp_whl.mkdir(parents=True, exist_ok=True)
for w in WHEELHOUSE_DIR.rglob('*.whl'):
    if 'cutlass' in w.name.lower():
        continue
    name = w.name.replace('cu128', '+cu128') if ('cu128' in w.name and '+' not in w.name) else w.name
    if not (tmp_whl / name).exists():
        os.symlink(w, tmp_whl / name)
wheels = sorted(str(w) for w in tmp_whl.glob('*.whl'))
print(len(wheels), 'wheelhouse wheels')
# 1. The full dependency sets of vLLM and the harness packages (torch from the cu128 index; Kaggle's image supplies
#    things like google-auth that the wheelhouse leaves out), with every version forced to the pinned Kaggle bench
#    image's (kaggle_image_overrides.txt, from dev/colab/kaggle_overrides.py). Without it, Colab's resolver pulled newer
#    openai/regex/pyzmq/uvloop/... and vLLM's API server froze twice on 2026-10-11; on Kaggle it never has. Overrides
#    drop extras such as fastapi[standard], so uvloop, httptools and email-validator (all in Kaggle's image) are named.
UV = ['uv', 'pip', 'install', '-q', '--python', PY]
OVERRIDES = K / 'datasets' / BENCH_DATASET / 'kaggle_image_overrides.txt'
assert OVERRIDES.exists(), 'bench dataset lacks kaggle_image_overrides.txt'
subprocess.run(UV + ['--index-strategy', 'unsafe-best-match', '--extra-index-url', 'https://download.pytorch.org/whl/cu128',
                     '--find-links', str(tmp_whl), '--override', str(OVERRIDES), 'vllm==0.19.1', 'torch==2.10.0',
                     'litellm==1.82.4', 'pytest', 'pytest-timeout', 'swegemma', 'adk-submission', 'adk-eval-core',
                     'google-adk==1.36.1', 'uvloop', 'httptools', 'email-validator'],
               check=True)
# 2. Exactly the starter's step: every wheelhouse wheel, no dependency changes.
subprocess.run(UV + ['--no-deps', '--reinstall', *wheels], check=True)
for pth in glob.glob('/content/py312/lib/python*/site-packages/*cutlass*.pth'):  # the starter removes broken cutlass hooks
    os.unlink(pth)
# The wheelhouse's transformers 5.13.1 needs huggingface_hub >= 1 (is_offline_mode); the overrides give Kaggle's 1.11.0.
subprocess.run(UV + ['--override', str(OVERRIDES), 'huggingface_hub>=1.0,<2'], check=True)
subprocess.run(UV + ['py-spy'], check=False)  # run_bench.py's stall watchdog dumps vLLM's stacks with it
subprocess.run([PY, '-c', 'import google.auth, google.genai, google.adk, swegemma.evaluate, adk_submission, vllm, litellm, yaml'],
               check=True)  # fail here, not 10 minutes into the bench
print(subprocess.run([PY, '-c', 'import sys, importlib.metadata as m; print(sys.version.split()[0], {p: m.version(p) for p in '
                      '("vllm", "torch", "swegemma", "adk-submission", "google-adk", "litellm", "starlette", "transformers")})'],
                     capture_output=True, text=True).stdout)
subprocess.run(f'uv pip freeze --python {PY} > /content/working/pip_freeze.txt', shell=True)
identity=json.loads(subprocess.check_output([PY,'-c',"import hashlib,importlib.metadata as m,json;from pathlib import Path;root=Path(m.distribution('vllm').locate_file(''));print(json.dumps({'packages':{p:m.version(p) for p in ['vllm', 'torch', 'swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm', 'transformers']},'sources':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in ['vllm/model_executor/models/gemma4.py', 'vllm/tool_parsers/gemma4_tool_parser.py', 'swegemma/tools/base.py']}}))"],text=True,env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}))
Path('/content/working/runtime-identity.json').write_text(json.dumps(identity,indent=2))
assert identity['packages']=={'vllm': '0.19.1', 'torch': '2.10.0+cu128', 'swegemma': '0.2.11', 'adk-submission': '0.2.13', 'adk-eval-core': '0.1.0', 'google-adk': '1.36.1', 'litellm': '1.82.4', 'transformers': '5.13.1'},'Engine package drift'
assert identity['sources']=={'vllm/model_executor/models/gemma4.py': '31c752290ca93c2d004b61e14f9bf7e6de2f11e59b538a903b3b409c9b96b5c5', 'vllm/tool_parsers/gemma4_tool_parser.py': '682b2152b76c031df9c58c3ffbb5b243945be5d8957ebdce00faef1b9de6b889', 'swegemma/tools/base.py': '535a0e6d121549b41906685d0e440e8709c4b8b434bc31dcc82fa7740ec66281'},'Captured runtime source drift'
print('Pinned scorer packages and sources matched; 31B structural queue prepared.',flush=True)
