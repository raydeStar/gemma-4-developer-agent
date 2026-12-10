"""Kaggle notebook probe: does a non-zero LoRA adapter change Gemma 4's output under adk_submission + vLLM?

The competition's sample adapters (main_lora, tool_lora) have non-zero lora_A and all-zero lora_B, so as
shipped they are no-ops. A forum report says filling B left logprobs unchanged, which would mean adapters
are not applied at all. This probe serves the base model plus three adapters built from the sample
(as shipped, B noise x0.05, B noise x1.0) and compares greedy output and top logprobs on fixed prompts.

Run from the bench notebook cell after the wheelhouse install (same exec pattern as bench_entry_gemma.py).
Writes /kaggle/working/bench/lora_probe.json. CPU-only parts were checked locally; the vLLM part needs L4x4.
"""

import glob
import json
import shutil
import time
import urllib.request
from pathlib import Path

import torch
from safetensors.torch import load_file, save_file

from adk_submission import VllmConfig, VllmServer, discover_adapters
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS

MODEL_PATH = Path('/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2')
OUT = Path('/kaggle/working/bench')
OUT.mkdir(parents=True, exist_ok=True)
PROBE = Path('/kaggle/working/probe_bundle')
report = {'started': time.time(), 'adapters': {}, 'requests': []}


def save():
    (OUT / 'lora_probe.json').write_text(json.dumps(report, indent=2, default=str))


sample = Path(sorted(glob.glob('/kaggle/input/**/sample_submission/adapters/main_lora', recursive=True)
                     + glob.glob('/kaggle/working/sample_submission/adapters/main_lora'))[0])
report['sample_adapter'] = str(sample)
if PROBE.exists():
    shutil.rmtree(PROBE)
(PROBE / 'adapters').mkdir(parents=True)
torch.manual_seed(0)
for name, scale in (('as_shipped', None), ('bnoise005', 0.05), ('bnoise1', 1.0)):
    dst = PROBE / 'adapters' / name
    dst.mkdir()
    shutil.copy(sample / 'adapter_config.json', dst / 'adapter_config.json')
    tensors = load_file(str(sample / 'adapter_model.safetensors'))
    if scale is not None:
        for key in tensors:
            if key.endswith('lora_B.weight'):
                tensors[key] = (torch.randn(tensors[key].shape) * scale).to(tensors[key].dtype)
    save_file(tensors, str(dst / 'adapter_model.safetensors'))
    report['adapters'][name] = {k: {'shape': list(v.shape), 'abs_mean': float(v.float().abs().mean())}
                                for k, v in tensors.items()}
save()

adapters = discover_adapters(str(PROBE), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
t0 = time.time()
server = VllmServer(VllmConfig(
    model=str(MODEL_PATH), port=8000, host='127.0.0.1',
    tool_call_parser='gemma4', reasoning_parser='gemma4',
    default_chat_template_kwargs={'enable_thinking': True},
    max_model_len=32768, dtype='bfloat16' if torch.cuda.is_bf16_supported() else 'auto',
    gpu_memory_utilization=0.90, enable_auto_tool_choice=True,
    enable_lora=True, max_loras=8, max_lora_rank=128,
    tensor_parallel_size=4 if torch.cuda.device_count() >= 4 else 1,
    startup_timeout=60 * 20,
), adapter_manifest=adapters)
server.start()
report['startup_seconds'] = round(time.time() - t0, 1)
save()


def call(path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:8000{path}', method='POST' if body else 'GET',
                                 data=json.dumps(body).encode() if body else None,
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer EMPTY'})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())


served = [m['id'] for m in call('/v1/models')['data']]
report['served_models'] = served
base = str(MODEL_PATH) if str(MODEL_PATH) in served else served[0]
PROMPTS = ['Write a Python function that returns the nth Fibonacci number.',
           'In one sentence, what does `git rebase` do?']
results = {}
for model in [base] + [m for m in served if m != base]:
    for prompt in PROMPTS:
        body = {'model': model, 'messages': [{'role': 'user', 'content': prompt}], 'temperature': 0,
                'max_tokens': 32, 'logprobs': True, 'top_logprobs': 5,
                'chat_template_kwargs': {'enable_thinking': False}}
        try:
            r = call('/v1/chat/completions', body)
            choice = r['choices'][0]
            toks = [(t['token'], round(t['logprob'], 4)) for t in (choice.get('logprobs') or {}).get('content', [])]
            row = {'model': model, 'prompt': prompt, 'text': choice['message'].get('content'), 'tokens': toks}
        except Exception as exc:  # keep going; an adapter failing to load is itself an answer
            row = {'model': model, 'prompt': prompt, 'error': f'{type(exc).__name__}: {exc}'}
        report['requests'].append(row)
        results[(model, prompt)] = row
        save()

verdict = {}
for model in served:
    if model == base:
        continue
    diffs = []
    for prompt in PROMPTS:
        a, b = results.get((base, prompt), {}), results.get((model, prompt), {})
        if 'tokens' not in a or 'tokens' not in b:
            diffs.append({'prompt': prompt, 'error': b.get('error') or a.get('error')})
            continue
        same_text = a['text'] == b['text']
        n = min(len(a['tokens']), len(b['tokens']))
        first_div = next((i for i in range(n) if a['tokens'][i][0] != b['tokens'][i][0]), None)
        lp = max((abs(a['tokens'][i][1] - b['tokens'][i][1]) for i in range(first_div if first_div is not None else n)),
                 default=0.0)
        diffs.append({'prompt': prompt, 'same_text': same_text, 'first_divergent_token': first_div,
                      'max_logprob_diff_before_divergence': round(lp, 5)})
    verdict[model] = diffs
report['verdict'] = verdict
report['finished'] = time.time()
save()
print(json.dumps(verdict, indent=1), flush=True)
print('Expect: as_shipped == base (B is zero). If bnoise1 also == base, adapters are not applied.', flush=True)
