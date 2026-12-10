"""Kaggle notebook probe 2: does vLLM serve a rank-32 all-linear Gemma 4 adapter, and what does it cost in speed?

Run 14 showed vLLM applies the sample adapter (rank 4, layer-0 q/o only). A trained adapter would be rank 32 on
q/k/v/o/gate/up/down of all 60 text layers (245M parameters, ~490 MB bf16; shapes from PEFT on the real config,
`lora_r32_shapes.json`, built by dev/lora/train_qlora.py's model). This probe builds two such adapters from the
shapes with random weights (zeroB_r32: B = 0, must equal base; small_r32 / small_r64: B noise x0.002) and measures:
  - does vLLM load them (with the competition's max_lora_rank 128, max_loras 8)?
  - does zeroB match base and does small change log-probs?
  - single-stream decode speed with and without an adapter (512 tokens, greedy, ignore_eos), 3 repeats each.
Writes /kaggle/working/bench/lora_probe_full.json. Same exec pattern as bench_entry_gemma.py ("mode": "lora_probe_full").
"""

import glob
import json
import shutil
import time
import urllib.request
from pathlib import Path

import torch
from safetensors.torch import save_file

from adk_submission import VllmConfig, VllmServer, discover_adapters
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS

HERE = Path(glob.glob('/kaggle/input/**/lora_probe_full_gemma.py', recursive=True)[0]).parent
MODEL_PATH = Path('/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2')
OUT = Path('/kaggle/working/bench')
OUT.mkdir(parents=True, exist_ok=True)
PROBE = Path('/kaggle/working/probe_bundle_full')
report = {'started': time.time(), 'adapters': {}, 'requests': [], 'speed': []}


def save():
    (OUT / 'lora_probe_full.json').write_text(json.dumps(report, indent=2, default=str))


spec = json.loads((HERE / 'lora_r32_shapes.json').read_text())
modules = sorted({k.split('.lora_')[0].split('.')[-1] for k in spec['shapes']})


def config(rank):
    return {'base_model_name_or_path': 'google/gemma-4-31b-it-qat-w4a16-ct', 'bias': 'none', 'fan_in_fan_out': False,
            'inference_mode': True, 'init_lora_weights': True, 'lora_alpha': rank, 'lora_dropout': 0.0,
            'modules_to_save': None, 'peft_type': 'LORA', 'r': rank, 'target_modules': modules,
            'task_type': 'CAUSAL_LM', 'use_dora': False, 'use_rslora': False}


def shape_at(key, shape, rank):  # the shapes file is rank 32: lora_A is [r, in], lora_B is [out, r]
    return [rank, shape[1]] if '.lora_A.' in key else [shape[0], rank]


if PROBE.exists():
    shutil.rmtree(PROBE)
torch.manual_seed(0)
for name, b_scale, rank in (('zeroB_r32', 0.0, 32), ('small_r32', 0.002, 32), ('small_r64', 0.002, 64)):
    dst = PROBE / 'adapters' / name
    dst.mkdir(parents=True)
    (dst / 'adapter_config.json').write_text(json.dumps(config(rank), indent=2))
    tensors = {}
    for key, shape in spec['shapes'].items():
        scale = 0.01 if '.lora_A.' in key else b_scale
        tensors[key] = (torch.randn(shape_at(key, shape, rank)) * scale).to(torch.bfloat16)
    save_file(tensors, str(dst / 'adapter_model.safetensors'))
    report['adapters'][name] = {'tensors': len(tensors), 'bytes': (dst / 'adapter_model.safetensors').stat().st_size,
                                'target_modules': modules}
save()

adapters = discover_adapters(str(PROBE), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
t0 = time.time()
try:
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
except Exception as exc:  # a load failure is the answer to the first question
    report['server_error'] = f'{type(exc).__name__}: {exc}'
    save()
    raise
report['startup_seconds'] = round(time.time() - t0, 1)
save()


def call(path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:8000{path}', method='POST' if body else 'GET',
                                 data=json.dumps(body).encode() if body else None,
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer EMPTY'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode())


served = [m['id'] for m in call('/v1/models')['data']]
report['served_models'] = served
base = str(MODEL_PATH) if str(MODEL_PATH) in served else served[0]
models = [base] + [m for m in served if m != base]
PROMPT = 'Write a Python function that returns the nth Fibonacci number, with a docstring and tests.'
results = {}
for model in models:
    body = {'model': model, 'messages': [{'role': 'user', 'content': PROMPT}], 'temperature': 0, 'max_tokens': 48,
            'logprobs': True, 'top_logprobs': 5, 'chat_template_kwargs': {'enable_thinking': False}}
    try:
        choice = call('/v1/chat/completions', body)['choices'][0]
        toks = [(t['token'], round(t['logprob'], 4)) for t in (choice.get('logprobs') or {}).get('content', [])]
        row = {'model': model, 'text': choice['message'].get('content'), 'tokens': toks}
    except Exception as exc:
        row = {'model': model, 'error': f'{type(exc).__name__}: {exc}'}
    report['requests'].append(row)
    results[model] = row
    save()

for rep in range(3):  # interleave so drift affects both equally
    for model in models:
        body = {'model': model, 'messages': [{'role': 'user', 'content': PROMPT}], 'temperature': 0,
                'max_tokens': 512, 'ignore_eos': True, 'chat_template_kwargs': {'enable_thinking': False}}
        t = time.time()
        try:
            usage = call('/v1/chat/completions', body).get('usage', {})
            dt = time.time() - t
            report['speed'].append({'model': model, 'rep': rep, 'seconds': round(dt, 2),
                                    'completion_tokens': usage.get('completion_tokens'),
                                    'tok_per_s': round((usage.get('completion_tokens') or 0) / dt, 2)})
        except Exception as exc:
            report['speed'].append({'model': model, 'rep': rep, 'error': f'{type(exc).__name__}: {exc}'})
        save()

verdict = {}
for model in models[1:]:
    a, b = results.get(base, {}), results.get(model, {})
    if 'tokens' in a and 'tokens' in b:
        n = min(len(a['tokens']), len(b['tokens']))
        first_div = next((i for i in range(n) if a['tokens'][i][0] != b['tokens'][i][0]), None)
        lp = max((abs(a['tokens'][i][1] - b['tokens'][i][1]) for i in range(first_div if first_div is not None else n)),
                 default=0.0)
        verdict[model] = {'same_text': a['text'] == b['text'], 'first_divergent_token': first_div,
                          'max_logprob_diff_before_divergence': round(lp, 5)}
    else:
        verdict[model] = {'error': b.get('error') or a.get('error')}
    speeds = [s['tok_per_s'] for s in report['speed'] if s.get('model') == model and 'tok_per_s' in s]
    verdict[model]['median_tok_per_s'] = sorted(speeds)[len(speeds) // 2] if speeds else None
base_speeds = [s['tok_per_s'] for s in report['speed'] if s.get('model') == base and 'tok_per_s' in s]
verdict['base_median_tok_per_s'] = sorted(base_speeds)[len(base_speeds) // 2] if base_speeds else None
report['verdict'] = verdict
report['finished'] = time.time()
save()
print(json.dumps(verdict, indent=1), flush=True)
print('Expect: zeroB_r32 == base; small_r32/small_r64 differ slightly (if they equal base, adapters are not applied). Speed ratio adapter/base = the decode cost of a rank-32 adapter.',
      flush=True)
