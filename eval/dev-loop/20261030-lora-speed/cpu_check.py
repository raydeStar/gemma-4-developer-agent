"""CPU checks for the LoRA speed probe (no GPU, no model, no network). Writes cpu-check.json beside this file.

  python eval/dev-loop/20261030-lora-speed/cpu_check.py   (needs torch and safetensors from the user site, so no -I)
"""
import glob
import hashlib
import importlib
import importlib.util
import json
import py_compile
import sys
import tempfile
import types
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WHEEL = ROOT / 'official/hosted-wheels-0.2.13/adk_submission-0.2.13-py3-none-any.whl'
results = []


def check(name, ok, detail=''):
    results.append({'check': name, 'ok': bool(ok), 'detail': str(detail)[:500]})


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_adapter(d, rank, layers=2, alpha=None):
    import torch
    from safetensors.torch import save_file
    shapes = {'q_proj': (5376, 8192), 'k_proj': (5376, 2048), 'v_proj': (5376, 2048), 'o_proj': (8192, 5376),
              'gate_proj': (5376, 1024), 'up_proj': (5376, 1024), 'down_proj': (1024, 5376)}
    g = torch.Generator().manual_seed(0)
    tensors = {}
    for layer in range(layers):
        for module, (fan_in, fan_out) in shapes.items():
            part = 'mlp' if module.endswith(('gate_proj', 'up_proj', 'down_proj')) else 'self_attn'
            key = f'base_model.model.model.language_model.layers.{layer}.{part}.{module}'
            tensors[key + '.lora_A.weight'] = torch.randn(rank, fan_in, generator=g).to(torch.bfloat16)
            tensors[key + '.lora_B.weight'] = torch.randn(fan_out, rank, generator=g).to(torch.bfloat16)
    d.mkdir(parents=True)
    save_file(tensors, str(d / 'adapter_model.safetensors'))
    (d / 'adapter_config.json').write_text(json.dumps({
        'peft_type': 'LORA', 'r': rank, 'lora_alpha': alpha or 2 * rank, 'target_modules': sorted(shapes),
        'base_model_name_or_path': 'google/gemma-4-31b-it-qat-w4a16-ct', 'rank_pattern': {}, 'alpha_pattern': {}}))
    return tensors


# 1. Kernel is built from probe.py and compiles
probe_src = (HERE / 'probe.py').read_text(encoding='utf-8')
kernel_path = HERE / 'kernel' / 'gemma_lora_speed_l4.py'
kernel_src = kernel_path.read_text(encoding='utf-8') if kernel_path.exists() else ''
probe_sha = hashlib.sha256(probe_src.encode()).hexdigest()
check('kernel embeds the current probe.py', repr(probe_src) in kernel_src and repr(probe_sha) in kernel_src,
      'run build_kernel.py after editing probe.py')
for path in (HERE / 'probe.py', kernel_path):
    try:
        py_compile.compile(str(path), doraise=True)
        check(f'{path.name} compiles', True)
    except Exception as exc:
        check(f'{path.name} compiles', False, exc)
check('kernel pins the reviewed offline runtime',
      "'def8ed16a08d18154db2c28f22359cd47744b273886d6c88f1c9eb4b348d9d6a'" in kernel_src)
meta = json.loads((HERE / 'kernel' / 'kernel-metadata.json').read_text())
check('kernel metadata: 4xL4, internet off, competition attached',
      meta['machine_shape'] == 'NvidiaL4' and meta['enable_internet'] is False and meta['enable_gpu'] is True
      and meta['competition_sources'] == ['gemma-4-developer-agent'] and meta['code_file'] == kernel_path.name, meta)
check('kernel metadata: inputs are the wheelhouse, offline wheels, RFT adapter and the 31B only',
      sorted(meta['dataset_sources']) == sorted(['metric/gemma-4-developer-agent-wheelhouse',
                                                 'raydestar/gemma-offline-wheels-20261016',
                                                 'raydestar/gemma-lora-rft-adapters-v2-20261021'])
      and meta['model_sources'] == ['google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2'], meta)
check('no bench dataset, task data or held-out input', not any(s in json.dumps(meta) + kernel_src for s in
      ('gemma-day-20261014', 'gemma-heldout', 'snapshots', 'tasks.jsonl')))

probe = load(HERE / 'probe.py', 'probe_under_test')

# 2. Adapter slicing
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    src = tmp / 'src'
    original = synthetic_adapter(src, 32, alpha=64)
    info8 = probe.slice_adapter(src, tmp / 'r8', 8)
    from safetensors.torch import load_file
    t8 = load_file(str(tmp / 'r8' / 'adapter_model.safetensors'))
    cfg8 = json.loads((tmp / 'r8' / 'adapter_config.json').read_text())
    same_slices = all((t8[k] == (v[:8] if k.endswith('lora_A.weight') else v[:, :8])).all() for k, v in original.items())
    check('rank-8 slice: shapes, values, config', info8['rank'] == 8 and cfg8['r'] == 8 and cfg8['lora_alpha'] == 16
          and set(t8) == set(original) and same_slices and len(info8['modules']) == 7, info8)
    info32 = probe.slice_adapter(src, tmp / 'r32', 32)
    check('rank-32 copy is byte-identical', (tmp / 'r32' / 'adapter_model.safetensors').read_bytes()
          == (src / 'adapter_model.safetensors').read_bytes() and info32['rank'] == 32, info32)
    try:
        probe.slice_adapter(src, tmp / 'r64', 64)
        check('refuses to slice upward', False)
    except ValueError:
        check('refuses to slice upward', True)

    # 3. The scorer's own flag assembly (adk_submission 0.2.13), imported without its heavy package __init__
    ext = tmp / 'wheel'
    with zipfile.ZipFile(WHEEL) as z:
        z.extractall(ext)
    pkg = types.ModuleType('adk_submission')
    pkg.__path__ = [str(ext / 'adk_submission')]
    sys.modules['adk_submission'] = pkg
    try:
        server = importlib.import_module('adk_submission.server')
        discovery = importlib.import_module('adk_submission.discovery')
        cmds = {}
        for name, rank in (('none', None), ('r8', 8), ('r32', 32)):
            manifest = None
            if rank is not None:
                sub = tmp / f'sub_{name}'
                probe.slice_adapter(src, sub / 'adapters' / f'lora_{name}', rank)
                manifest = discovery.discover_adapters(str(sub))
            config = server.VllmConfig(model='/m', port=8000, host='127.0.0.1', tool_call_parser='gemma4',
                                       reasoning_parser='gemma4', default_chat_template_kwargs={'enable_thinking': True},
                                       max_model_len=32768, dtype='bfloat16', gpu_memory_utilization=0.90,
                                       enable_auto_tool_choice=True, tensor_parallel_size=4, startup_timeout=1200)
            cmds[name] = server.VllmServer(config, adapter_manifest=manifest).build_cmd()

        def flag(cmd, name):
            return cmd[cmd.index(name) + 1] if name in cmd else None
        check('scorer flags, no adapter: LoRA off', '--enable-lora' not in cmds['none'], cmds['none'][3:])
        check('scorer flags, rank 8: --max-loras 1 --max-lora-rank 8',
              '--enable-lora' in cmds['r8'] and flag(cmds['r8'], '--max-loras') == '1'
              and flag(cmds['r8'], '--max-lora-rank') == '8' and any(a.startswith('lora_r8=') for a in cmds['r8']),
              cmds['r8'][-6:])
        check('scorer flags, rank 32: --max-loras 1 --max-lora-rank 32',
              flag(cmds['r32'], '--max-loras') == '1' and flag(cmds['r32'], '--max-lora-rank') == '32', cmds['r32'][-6:])
        check('the 10 Oct probe flags (8 / 128) are not what the scorer would use',
              flag(cmds['r8'], '--max-loras') != '8' and flag(cmds['r8'], '--max-lora-rank') != '128')
    except Exception as exc:
        check('scorer flag assembly importable on CPU', False, f'{type(exc).__name__}: {exc}')

# 4. Stream summary and the fixed rule
events = [(10.5, {'choices': [{'delta': {'role': 'assistant'}}]}), (11.0, {'choices': [{'delta': {'content': 'a'}}]}),
          (12.0, {'choices': [{'delta': {'content': 'b'}}]}),
          (13.0, {'choices': [], 'usage': {'prompt_tokens': 2000, 'completion_tokens': 101}})]
s = probe.summarize_stream(10.0, events, 14.0)
check('stream summary: ttft, total, per-token time', s == {'prompt_tokens': 2000, 'completion_tokens': 101,
                                                           'ttft_s': 1.0, 'total_s': 4.0, 'tpot_ms': 30.0}, s)
try:
    probe.summarize_stream(0.0, [(1.0, {'choices': [{'delta': {'content': 'a'}}]})], 2.0)
    check('stream without usage is an error, not a number', False)
except ValueError:
    check('stream without usage is an error, not a number', True)
base = [30.0, 30.2, 29.8, 30.1, 30.0]
cases = {'VIABLE': [31.5] * 5, 'CONDITIONAL': [32.0] * 5, 'CLOSED': [34.5] * 5}
check('rule: <= 5% VIABLE, >= 15% CLOSED, else CONDITIONAL',
      all(probe.verdict(base, v)['label'] == k for k, v in cases.items())
      and probe.verdict(base, [31.5] * 5)['overhead'] == 0.05 and probe.verdict(base, [34.5] * 5)['overhead'] == 0.15
      and probe.verdict([], [1.0])['label'] == 'INCONCLUSIVE', {k: probe.verdict(base, v) for k, v in cases.items()})
check('same prompts in every condition, unique within a condition',
      len({probe.prompt_text(__import__('random').Random(1), f'd-{i}', 50) for i in range(5)}) == 5)

# 5. GPU release after stop (nvidia-smi mocked)
real_used, real_run = probe.gpu_used_mib, probe.subprocess.run
try:
    probe.gpu_used_mib = lambda: [300, 310, 305, 299]
    freed = probe.free_gpus(wait_s=2)
    seq = __import__('itertools').repeat([20000] * 4)
    probe.gpu_used_mib = lambda: next(seq)
    probe.subprocess.run = lambda *a, **k: types.SimpleNamespace(stdout='')
    probe.time.sleep = lambda s: None
    try:
        probe.free_gpus(wait_s=0.01)
        held = False
    except RuntimeError:
        held = True
    check('GPU release: returns when freed, raises when memory stays held', freed['used_mib'][0] == 300 and held, freed)
finally:
    probe.gpu_used_mib, probe.subprocess.run = real_used, real_run

passed = sum(r['ok'] for r in results)
report = {'passed': passed, 'total': len(results), 'all_pass': passed == len(results), 'checks': results,
          'probe_sha256': probe_sha}
(HERE / 'cpu-check.json').write_text(json.dumps(report, indent=2))
for r in results:
    print('PASS' if r['ok'] else 'FAIL', r['check'], '' if r['ok'] else r['detail'])
print(f'{passed}/{len(results)}', 'ALL PASS' if report['all_pass'] else 'FAILURES')
