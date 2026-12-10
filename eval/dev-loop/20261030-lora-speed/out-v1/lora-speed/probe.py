"""LoRA decode-speed probe on the scorer's real flags (30 Oct 2026, Claude).

Question: what does serving one LoRA adapter cost on Kaggle 4xL4 when vLLM is started by the scorer's own
adk_submission 0.2.13 code? That code passes --max-loras <number of adapters> and --max-lora-rank <adapter rank rounded
up>, not the 8 / 128 our 10 Oct probe and bench kernels used (research/ai-briefs-20261030/SYNTHESIS_2026-10-30.md).

Three conditions, each on a freshly started server, same requests:
  none  no adapter (no --enable-lora at all)
  r8    one adapter: our RFT adapter sliced to rank 8 (same modules and layers)
  r32   one adapter: our RFT adapter as trained (rft_v2_r32_e2, all-linear, rank 32)
Requests go one at a time (the agent's pattern), streamed, to the adapter's served name. Prompts are unique random words,
so prefix caching cannot help. Thinking is off and the output length is forced (min_tokens = max_tokens, ignore_eos), so
every condition decodes the same number of tokens.

Rule (fixed 30 Oct, before any result): decode overhead = median per-token time with the adapter / without - 1.
  rank 8 overhead <= 5%   -> VIABLE: LoRA on the 31B is open; a training plan comes next (paid compute: owner's word)
  rank 8 overhead >= 15%  -> CLOSED: LoRA on the 31B stays shelved
  otherwise               -> CONDITIONAL: only an adapter expected to cut tokens by at least the overhead
  any condition failing to start or to answer -> INCONCLUSIVE (no retry)

Runs under the harness interpreter (/content/py312/bin/python) that offline_runtime.setup builds.
  python probe.py --model <dir> --adapter-src <dir with adapter_config.json + adapter_model.safetensors> --out <dir>
"""
import argparse
import contextlib
import json
import os
import random
import shutil
import signal
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

CONDITIONS = (('none', None), ('r8', 8), ('r32', 32))
WARMUP = dict(n=2, words=1500, gen=256)
DECODE = dict(n=5, words=1500, gen=768)
LONGCTX = dict(n=3, words=12000, gen=256)
VIABLE_AT, CLOSED_AT = 0.05, 0.15
WORDS = ('the of and to in is that for it as with was on be by this are from at or an have not but which one all were '
         'their there been has more would when will other what into time only some could these two may first then do '
         'any like my now over such our man me even most made after also did many before must through back years where '
         'much your way well down should because each just those people how too little state good very make world still '
         'own see men work long get here between both life being under never day same another know while last might us '
         'great old year off come since against go came right used take three states himself few house use during without '
         'again place around however home small found thought went say part once general high upon school every keep '
         'value function return module error config request result system number string object method class field').split()


def slice_adapter(src_dir, dst_dir, rank):
    """Write src's adapter to dst at `rank` (A[:rank], B[:, :rank]); rank equal to the source copies it unchanged."""
    import torch  # noqa: F401  (safetensors.torch needs it)
    from safetensors.torch import load_file, save_file
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    cfg = json.loads((src_dir / 'adapter_config.json').read_text())
    src_rank = int(cfg['r'])
    if rank > src_rank:
        raise ValueError(f'cannot slice rank {src_rank} up to {rank}')
    dst_dir.mkdir(parents=True)
    tensors = load_file(str(src_dir / 'adapter_model.safetensors'))
    if rank == src_rank:
        shutil.copy2(src_dir / 'adapter_config.json', dst_dir / 'adapter_config.json')
        shutil.copy2(src_dir / 'adapter_model.safetensors', dst_dir / 'adapter_model.safetensors')
        out = tensors
    else:
        out = {}
        for key, value in tensors.items():
            if key.endswith('lora_A.weight'):
                out[key] = value[:rank].contiguous()
            elif key.endswith('lora_B.weight'):
                out[key] = value[:, :rank].contiguous()
            else:
                out[key] = value
        alpha = cfg.get('lora_alpha', 2 * src_rank)
        cfg.update(r=rank, lora_alpha=max(1, int(round(alpha * rank / src_rank))), rank_pattern={}, alpha_pattern={})
        (dst_dir / 'adapter_config.json').write_text(json.dumps(cfg, indent=2))
        save_file(out, str(dst_dir / 'adapter_model.safetensors'))
    ranks = ({v.shape[0] for k, v in out.items() if k.endswith('lora_A.weight')}
             | {v.shape[1] for k, v in out.items() if k.endswith('lora_B.weight')})
    if ranks != {rank}:
        raise ValueError(f'ranks after slicing: {sorted(ranks)}')
    return {'rank': rank, 'source_rank': src_rank, 'lora_alpha': json.loads((dst_dir / 'adapter_config.json').read_text()).get('lora_alpha'),
            'tensors': len(out), 'modules': sorted({k.split('.')[-3] for k in out if '.lora_' in k}),
            'bytes': (dst_dir / 'adapter_model.safetensors').stat().st_size}


def summarize_stream(t_start, events, t_end):
    """events: [(t, chunk)] from the SSE stream. Returns token counts, time to first token and per-token decode time."""
    first, usage = None, None
    for t, obj in events:
        if obj.get('usage'):
            usage = obj['usage']
        for choice in obj.get('choices') or []:
            delta = choice.get('delta') or {}
            if first is None and any(delta.get(k) for k in ('content', 'reasoning_content', 'reasoning')):
                first = t
    if usage is None or first is None:
        raise ValueError('stream ended without usage or without any token')
    completion = int(usage['completion_tokens'])
    return {'prompt_tokens': int(usage['prompt_tokens']), 'completion_tokens': completion,
            'ttft_s': round(first - t_start, 4), 'total_s': round(t_end - t_start, 4),
            'tpot_ms': round((t_end - first) / max(1, completion - 1) * 1000, 4)}


def verdict(tpot_none, tpot_r8):
    """The fixed rule: overhead of the rank-8 adapter on median decode time per token."""
    if not tpot_none or not tpot_r8:
        return {'label': 'INCONCLUSIVE', 'overhead': None}
    overhead = round(statistics.median(tpot_r8) / statistics.median(tpot_none) - 1, 4)  # rounded before comparing
    label = 'VIABLE' if overhead <= VIABLE_AT else 'CLOSED' if overhead >= CLOSED_AT else 'CONDITIONAL'
    return {'label': label, 'overhead': overhead}


def prompt_text(rng, tag, words):
    return (f'Request {tag}. Read these notes, then keep writing them in the same style.\n\n'
            + ' '.join(rng.choice(WORDS) for _ in range(words)))


def stream(base_url, model, prompt, gen):
    body = {'model': model, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': gen, 'min_tokens': gen,
            'ignore_eos': True, 'temperature': 0, 'stream': True, 'stream_options': {'include_usage': True},
            'chat_template_kwargs': {'enable_thinking': False}}
    req = urllib.request.Request(base_url.rstrip('/') + '/chat/completions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer EMPTY'})
    events = []
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=900) as resp:
        for raw in resp:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            events.append((time.perf_counter(), json.loads(data)))
    return summarize_stream(t0, events, time.perf_counter())


def run_condition(name, rank, args, report, save):
    from adk_submission import VllmConfig, VllmServer, discover_adapters
    row = report['conditions'][name] = {'rank': rank}
    manifest = None
    if rank is not None:
        sub = Path(args.out) / f'sub_{name}'
        row['adapter'] = slice_adapter(args.adapter_src, sub / 'adapters' / f'lora_{name}', rank)
        manifest = discover_adapters(str(sub))
    # The starter notebook's settings (as our bench kernels), with adk_submission 0.2.13's own LoRA defaults.
    config = VllmConfig(model=str(args.model), port=8000, host='127.0.0.1', tool_call_parser='gemma4',
                        reasoning_parser='gemma4', default_chat_template_kwargs={'enable_thinking': True},
                        max_model_len=32768, dtype='bfloat16', gpu_memory_utilization=0.90,
                        enable_auto_tool_choice=True, tensor_parallel_size=4, startup_timeout=60 * 20)
    server = VllmServer(config, adapter_manifest=manifest)
    row['cmd'] = server.build_cmd()
    save()
    t0 = time.monotonic()
    server.start()
    try:
        row['startup_s'] = round(time.monotonic() - t0, 1)
        base_url = server.base_url
        with urllib.request.urlopen(base_url.rstrip('/') + '/models', timeout=60) as resp:
            served = [m['id'] for m in json.loads(resp.read().decode())['data']]
        row['served_models'] = served
        model = f'lora_{name}' if rank is not None else next(m for m in served if not m.startswith('lora_'))
        if model not in served:
            raise RuntimeError(f'{model} not served: {served}')
        row['model'] = model
        rng = random.Random(20261030)  # the same prompts in every condition
        for phase, spec in (('warmup', WARMUP), ('decode', DECODE), ('longctx', LONGCTX)):
            row[phase] = []
            for i in range(spec['n']):
                row[phase].append(stream(base_url, model, prompt_text(rng, f'{phase}-{i}', spec['words']), spec['gen']))
                save()
        for phase in ('decode', 'longctx'):
            row[phase + '_median_tpot_ms'] = statistics.median(r['tpot_ms'] for r in row[phase])
            row[phase + '_median_ttft_s'] = statistics.median(r['ttft_s'] for r in row[phase])
    finally:
        with contextlib.suppress(Exception):  # stop() deletes the log
            shutil.copy2(server.log_path, Path(args.out) / f'vllm_{name}.log')
        server.stop(timeout=60)
        row['gpu_after_stop'] = free_gpus()
        shutil.rmtree(Path(args.out) / f'sub_{name}', ignore_errors=True)  # keep the output download small
        save()


def gpu_used_mib():
    out = subprocess.run('nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits', shell=True,
                         capture_output=True, text=True).stdout
    return [int(x) for x in out.split()]


def free_gpus(limit_mib=2000, wait_s=180):
    """stop() terminates only vLLM's main process; wait for its workers to release the GPUs, then kill leftovers."""
    deadline = time.monotonic() + wait_s
    killed = []
    while True:
        used = gpu_used_mib()
        if used and max(used) < limit_mib:
            return {'used_mib': used, 'killed': killed}
        if time.monotonic() > deadline:
            raise RuntimeError(f'GPUs not released after stop: {used} MiB, killed {killed}')
        if time.monotonic() > deadline - wait_s / 2 and not killed:
            out = subprocess.run('nvidia-smi --query-compute-apps=pid --format=csv,noheader', shell=True,
                                 capture_output=True, text=True).stdout
            for pid in {int(p) for p in out.split()} - {os.getpid()}:
                with contextlib.suppress(Exception):
                    os.kill(pid, signal.SIGKILL)
                    killed.append(pid)
        time.sleep(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--adapter-src', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {'started_unix': time.time(), 'conditions': {}, 'rule': {'viable_at': VIABLE_AT, 'closed_at': CLOSED_AT}}

    def save():
        (out / 'result.json').write_text(json.dumps(report, indent=2, default=str))

    try:
        for name, rank in CONDITIONS:
            run_condition(name, rank, args, report, save)
        c = report['conditions']
        report['verdict'] = verdict([r['tpot_ms'] for r in c['none']['decode']], [r['tpot_ms'] for r in c['r8']['decode']])
        report['r32_overhead'] = verdict([r['tpot_ms'] for r in c['none']['decode']],
                                         [r['tpot_ms'] for r in c['r32']['decode']])['overhead']
        for phase in ('longctx',):
            base = c['none'][phase + '_median_tpot_ms']
            report[phase + '_overhead'] = {n: round(c[n][phase + '_median_tpot_ms'] / base - 1, 4) for n in ('r8', 'r32')}
    except BaseException as exc:
        report['verdict'] = {'label': 'INCONCLUSIVE', 'overhead': None, 'error': f'{type(exc).__name__}: {exc}'[-2000:]}
    finally:
        report['finished_unix'] = time.time()
        save()
        print('VERDICT', json.dumps(report.get('verdict')), 'r32', report.get('r32_overhead'), flush=True)


if __name__ == '__main__':
    main()
