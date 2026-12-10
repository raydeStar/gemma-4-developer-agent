"""Kaggle 4xL4 LoRA decode-speed probe on the scorer's real flags (staged 2026-10-30, Claude).

Builds the harness runtime exactly as our bench kernels do (offline_runtime.setup from the reviewed
raydestar/gemma-offline-wheels-20261016), then runs the embedded probe.py (sha256 below; source
eval/dev-loop/20261030-lora-speed/probe.py) under that interpreter. The probe starts vLLM three times through the
scorer's own adk_submission 0.2.13 VllmServer: no adapter, our RFT adapter sliced to rank 8, and the RFT adapter as
trained (rank 32). It times identical streamed requests. Rule and conditions: probe.py's docstring.

Inputs: competition wheelhouse, offline wheels, the 31B model, raydestar/gemma-lora-rft-adapters-v2-20261021
(rft_v2_r32_e2). No bench dataset, no tasks, no task data. Internet off (competition attached, as 4xL4 requires).
Outputs: /kaggle/working/lora-speed/ (result.json, kaggle-run.json, logs). No retries; failures are recorded.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import traceback

START = time.monotonic()
OFFLINE_DATASET = 'raydestar/gemma-offline-wheels-20261016'
OFFLINE_RUNTIME_SHA256 = 'def8ed16a08d18154db2c28f22359cd47744b273886d6c88f1c9eb4b348d9d6a'
WHEELHOUSE_DATASET = 'metric/gemma-4-developer-agent-wheelhouse'
ADAPTER_DATASET = 'raydestar/gemma-lora-rft-adapters-v2-20261021'
ADAPTER_PREFIX = 'rft_v2_r32_e2__'
MODEL_HANDLE = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
PROBE_CAP_MINUTES = 80  # the probe itself; the whole session is expected at ~55 min

KI = Path('/kaggle/input')
CONTENT = Path('/content')
OUT = Path('/kaggle/working/lora-speed')
OUT.mkdir(parents=True, exist_ok=False)  # one attempt per session
record = {'started_unix': time.time()}

PROBE_SHA256 = 'bc08e885c662ba73f7c911eaa0e8ea4bca3fef6c0af1cab148e5dd4ecc30c6f8'
PROBE_SOURCE = '"""LoRA decode-speed probe on the scorer\'s real flags (30 Oct 2026, Claude).\n\nQuestion: what does serving one LoRA adapter cost on Kaggle 4xL4 when vLLM is started by the scorer\'s own\nadk_submission 0.2.13 code? That code passes --max-loras <number of adapters> and --max-lora-rank <adapter rank rounded\nup>, not the 8 / 128 our 10 Oct probe and bench kernels used (research/ai-briefs-20261030/SYNTHESIS_2026-10-30.md).\n\nThree conditions, each on a freshly started server, same requests:\n  none  no adapter (no --enable-lora at all)\n  r8    one adapter: our RFT adapter sliced to rank 8 (same modules and layers)\n  r32   one adapter: our RFT adapter as trained (rft_v2_r32_e2, all-linear, rank 32)\nRequests go one at a time (the agent\'s pattern), streamed, to the adapter\'s served name. Prompts are unique random words,\nso prefix caching cannot help. Thinking is off and the output length is forced (min_tokens = max_tokens, ignore_eos), so\nevery condition decodes the same number of tokens.\n\nRule (fixed 30 Oct, before any result): decode overhead = median per-token time with the adapter / without - 1.\n  rank 8 overhead <= 5%   -> VIABLE: LoRA on the 31B is open; a training plan comes next (paid compute: owner\'s word)\n  rank 8 overhead >= 15%  -> CLOSED: LoRA on the 31B stays shelved\n  otherwise               -> CONDITIONAL: only an adapter expected to cut tokens by at least the overhead\n  any condition failing to start or to answer -> INCONCLUSIVE (no retry)\n\nRuns under the harness interpreter (/content/py312/bin/python) that offline_runtime.setup builds.\n  python probe.py --model <dir> --adapter-src <dir with adapter_config.json + adapter_model.safetensors> --out <dir>\n"""\nimport argparse\nimport contextlib\nimport json\nimport os\nimport random\nimport shutil\nimport signal\nimport statistics\nimport subprocess\nimport time\nimport urllib.request\nfrom pathlib import Path\n\nCONDITIONS = ((\'none\', None), (\'r8\', 8), (\'r32\', 32))\nWARMUP = dict(n=2, words=1500, gen=256)\nDECODE = dict(n=5, words=1500, gen=768)\nLONGCTX = dict(n=3, words=12000, gen=256)\nVIABLE_AT, CLOSED_AT = 0.05, 0.15\nWORDS = (\'the of and to in is that for it as with was on be by this are from at or an have not but which one all were \'\n         \'their there been has more would when will other what into time only some could these two may first then do \'\n         \'any like my now over such our man me even most made after also did many before must through back years where \'\n         \'much your way well down should because each just those people how too little state good very make world still \'\n         \'own see men work long get here between both life being under never day same another know while last might us \'\n         \'great old year off come since against go came right used take three states himself few house use during without \'\n         \'again place around however home small found thought went say part once general high upon school every keep \'\n         \'value function return module error config request result system number string object method class field\').split()\n\n\ndef slice_adapter(src_dir, dst_dir, rank):\n    """Write src\'s adapter to dst at `rank` (A[:rank], B[:, :rank]); rank equal to the source copies it unchanged."""\n    import torch  # noqa: F401  (safetensors.torch needs it)\n    from safetensors.torch import load_file, save_file\n    src_dir, dst_dir = Path(src_dir), Path(dst_dir)\n    cfg = json.loads((src_dir / \'adapter_config.json\').read_text())\n    src_rank = int(cfg[\'r\'])\n    if rank > src_rank:\n        raise ValueError(f\'cannot slice rank {src_rank} up to {rank}\')\n    dst_dir.mkdir(parents=True)\n    tensors = load_file(str(src_dir / \'adapter_model.safetensors\'))\n    if rank == src_rank:\n        shutil.copy2(src_dir / \'adapter_config.json\', dst_dir / \'adapter_config.json\')\n        shutil.copy2(src_dir / \'adapter_model.safetensors\', dst_dir / \'adapter_model.safetensors\')\n        out = tensors\n    else:\n        out = {}\n        for key, value in tensors.items():\n            if key.endswith(\'lora_A.weight\'):\n                out[key] = value[:rank].contiguous()\n            elif key.endswith(\'lora_B.weight\'):\n                out[key] = value[:, :rank].contiguous()\n            else:\n                out[key] = value\n        alpha = cfg.get(\'lora_alpha\', 2 * src_rank)\n        cfg.update(r=rank, lora_alpha=max(1, int(round(alpha * rank / src_rank))), rank_pattern={}, alpha_pattern={})\n        (dst_dir / \'adapter_config.json\').write_text(json.dumps(cfg, indent=2))\n        save_file(out, str(dst_dir / \'adapter_model.safetensors\'))\n    ranks = ({v.shape[0] for k, v in out.items() if k.endswith(\'lora_A.weight\')}\n             | {v.shape[1] for k, v in out.items() if k.endswith(\'lora_B.weight\')})\n    if ranks != {rank}:\n        raise ValueError(f\'ranks after slicing: {sorted(ranks)}\')\n    return {\'rank\': rank, \'source_rank\': src_rank, \'lora_alpha\': json.loads((dst_dir / \'adapter_config.json\').read_text()).get(\'lora_alpha\'),\n            \'tensors\': len(out), \'modules\': sorted({k.split(\'.\')[-3] for k in out if \'.lora_\' in k}),\n            \'bytes\': (dst_dir / \'adapter_model.safetensors\').stat().st_size}\n\n\ndef summarize_stream(t_start, events, t_end):\n    """events: [(t, chunk)] from the SSE stream. Returns token counts, time to first token and per-token decode time."""\n    first, usage = None, None\n    for t, obj in events:\n        if obj.get(\'usage\'):\n            usage = obj[\'usage\']\n        for choice in obj.get(\'choices\') or []:\n            delta = choice.get(\'delta\') or {}\n            if first is None and any(delta.get(k) for k in (\'content\', \'reasoning_content\', \'reasoning\')):\n                first = t\n    if usage is None or first is None:\n        raise ValueError(\'stream ended without usage or without any token\')\n    completion = int(usage[\'completion_tokens\'])\n    return {\'prompt_tokens\': int(usage[\'prompt_tokens\']), \'completion_tokens\': completion,\n            \'ttft_s\': round(first - t_start, 4), \'total_s\': round(t_end - t_start, 4),\n            \'tpot_ms\': round((t_end - first) / max(1, completion - 1) * 1000, 4)}\n\n\ndef verdict(tpot_none, tpot_r8):\n    """The fixed rule: overhead of the rank-8 adapter on median decode time per token."""\n    if not tpot_none or not tpot_r8:\n        return {\'label\': \'INCONCLUSIVE\', \'overhead\': None}\n    overhead = round(statistics.median(tpot_r8) / statistics.median(tpot_none) - 1, 4)  # rounded before comparing\n    label = \'VIABLE\' if overhead <= VIABLE_AT else \'CLOSED\' if overhead >= CLOSED_AT else \'CONDITIONAL\'\n    return {\'label\': label, \'overhead\': overhead}\n\n\ndef prompt_text(rng, tag, words):\n    return (f\'Request {tag}. Read these notes, then keep writing them in the same style.\\n\\n\'\n            + \' \'.join(rng.choice(WORDS) for _ in range(words)))\n\n\ndef stream(base_url, model, prompt, gen):\n    body = {\'model\': model, \'messages\': [{\'role\': \'user\', \'content\': prompt}], \'max_tokens\': gen, \'min_tokens\': gen,\n            \'ignore_eos\': True, \'temperature\': 0, \'stream\': True, \'stream_options\': {\'include_usage\': True},\n            \'chat_template_kwargs\': {\'enable_thinking\': False}}\n    req = urllib.request.Request(base_url.rstrip(\'/\') + \'/chat/completions\', data=json.dumps(body).encode(),\n                                 headers={\'Content-Type\': \'application/json\', \'Authorization\': \'Bearer EMPTY\'})\n    events = []\n    t0 = time.perf_counter()\n    with urllib.request.urlopen(req, timeout=900) as resp:\n        for raw in resp:\n            line = raw.decode(\'utf-8\', \'replace\').strip()\n            if not line.startswith(\'data:\'):\n                continue\n            data = line[5:].strip()\n            if data == \'[DONE]\':\n                break\n            events.append((time.perf_counter(), json.loads(data)))\n    return summarize_stream(t0, events, time.perf_counter())\n\n\ndef run_condition(name, rank, args, report, save):\n    from adk_submission import VllmConfig, VllmServer, discover_adapters\n    row = report[\'conditions\'][name] = {\'rank\': rank}\n    manifest = None\n    if rank is not None:\n        sub = Path(args.out) / f\'sub_{name}\'\n        row[\'adapter\'] = slice_adapter(args.adapter_src, sub / \'adapters\' / f\'lora_{name}\', rank)\n        manifest = discover_adapters(str(sub))\n    # The starter notebook\'s settings (as our bench kernels), with adk_submission 0.2.13\'s own LoRA defaults.\n    config = VllmConfig(model=str(args.model), port=8000, host=\'127.0.0.1\', tool_call_parser=\'gemma4\',\n                        reasoning_parser=\'gemma4\', default_chat_template_kwargs={\'enable_thinking\': True},\n                        max_model_len=32768, dtype=\'bfloat16\', gpu_memory_utilization=0.90,\n                        enable_auto_tool_choice=True, tensor_parallel_size=4, startup_timeout=60 * 20)\n    server = VllmServer(config, adapter_manifest=manifest)\n    row[\'cmd\'] = server.build_cmd()\n    save()\n    t0 = time.monotonic()\n    server.start()\n    try:\n        row[\'startup_s\'] = round(time.monotonic() - t0, 1)\n        base_url = server.base_url\n        with urllib.request.urlopen(base_url.rstrip(\'/\') + \'/models\', timeout=60) as resp:\n            served = [m[\'id\'] for m in json.loads(resp.read().decode())[\'data\']]\n        row[\'served_models\'] = served\n        model = f\'lora_{name}\' if rank is not None else next(m for m in served if not m.startswith(\'lora_\'))\n        if model not in served:\n            raise RuntimeError(f\'{model} not served: {served}\')\n        row[\'model\'] = model\n        rng = random.Random(20261030)  # the same prompts in every condition\n        for phase, spec in ((\'warmup\', WARMUP), (\'decode\', DECODE), (\'longctx\', LONGCTX)):\n            row[phase] = []\n            for i in range(spec[\'n\']):\n                row[phase].append(stream(base_url, model, prompt_text(rng, f\'{phase}-{i}\', spec[\'words\']), spec[\'gen\']))\n                save()\n        for phase in (\'decode\', \'longctx\'):\n            row[phase + \'_median_tpot_ms\'] = statistics.median(r[\'tpot_ms\'] for r in row[phase])\n            row[phase + \'_median_ttft_s\'] = statistics.median(r[\'ttft_s\'] for r in row[phase])\n    finally:\n        with contextlib.suppress(Exception):  # stop() deletes the log\n            shutil.copy2(server.log_path, Path(args.out) / f\'vllm_{name}.log\')\n        server.stop(timeout=60)\n        row[\'gpu_after_stop\'] = free_gpus()\n        shutil.rmtree(Path(args.out) / f\'sub_{name}\', ignore_errors=True)  # keep the output download small\n        save()\n\n\ndef gpu_used_mib():\n    out = subprocess.run(\'nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits\', shell=True,\n                         capture_output=True, text=True).stdout\n    return [int(x) for x in out.split()]\n\n\ndef free_gpus(limit_mib=2000, wait_s=180):\n    """stop() terminates only vLLM\'s main process; wait for its workers to release the GPUs, then kill leftovers."""\n    deadline = time.monotonic() + wait_s\n    killed = []\n    while True:\n        used = gpu_used_mib()\n        if used and max(used) < limit_mib:\n            return {\'used_mib\': used, \'killed\': killed}\n        if time.monotonic() > deadline:\n            raise RuntimeError(f\'GPUs not released after stop: {used} MiB, killed {killed}\')\n        if time.monotonic() > deadline - wait_s / 2 and not killed:\n            out = subprocess.run(\'nvidia-smi --query-compute-apps=pid --format=csv,noheader\', shell=True,\n                                 capture_output=True, text=True).stdout\n            for pid in {int(p) for p in out.split()} - {os.getpid()}:\n                with contextlib.suppress(Exception):\n                    os.kill(pid, signal.SIGKILL)\n                    killed.append(pid)\n        time.sleep(5)\n\n\ndef main():\n    ap = argparse.ArgumentParser()\n    ap.add_argument(\'--model\', required=True)\n    ap.add_argument(\'--adapter-src\', required=True)\n    ap.add_argument(\'--out\', required=True)\n    args = ap.parse_args()\n    out = Path(args.out)\n    out.mkdir(parents=True, exist_ok=True)\n    report = {\'started_unix\': time.time(), \'conditions\': {}, \'rule\': {\'viable_at\': VIABLE_AT, \'closed_at\': CLOSED_AT}}\n\n    def save():\n        (out / \'result.json\').write_text(json.dumps(report, indent=2, default=str))\n\n    try:\n        for name, rank in CONDITIONS:\n            run_condition(name, rank, args, report, save)\n        c = report[\'conditions\']\n        report[\'verdict\'] = verdict([r[\'tpot_ms\'] for r in c[\'none\'][\'decode\']], [r[\'tpot_ms\'] for r in c[\'r8\'][\'decode\']])\n        report[\'r32_overhead\'] = verdict([r[\'tpot_ms\'] for r in c[\'none\'][\'decode\']],\n                                         [r[\'tpot_ms\'] for r in c[\'r32\'][\'decode\']])[\'overhead\']\n        for phase in (\'longctx\',):\n            base = c[\'none\'][phase + \'_median_tpot_ms\']\n            report[phase + \'_overhead\'] = {n: round(c[n][phase + \'_median_tpot_ms\'] / base - 1, 4) for n in (\'r8\', \'r32\')}\n    except BaseException as exc:\n        report[\'verdict\'] = {\'label\': \'INCONCLUSIVE\', \'overhead\': None, \'error\': f\'{type(exc).__name__}: {exc}\'[-2000:]}\n    finally:\n        report[\'finished_unix\'] = time.time()\n        save()\n        print(\'VERDICT\', json.dumps(report.get(\'verdict\')), \'r32\', report.get(\'r32_overhead\'), flush=True)\n\n\nif __name__ == \'__main__\':\n    main()\n'


def save_record():
    (OUT / 'kaggle-run.json').write_text(json.dumps(record, indent=2, default=str))


def sh(cmd, timeout=120):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def locate(candidates, marker):
    hits = [Path(c) for c in candidates if (Path(c) / marker).exists()]
    assert hits, f'Missing Kaggle input: none of {candidates} contains {marker}'
    return hits[0]


try:
    assert hashlib.sha256(PROBE_SOURCE.encode()).hexdigest() == PROBE_SHA256, 'embedded probe differs from its hash'
    gpu = sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader')
    record['gpu'] = gpu
    record['input_listing'] = sh('ls /kaggle/input /kaggle/input/* 2>&1 | head -40')
    save_record()
    print('GPU', gpu, flush=True)
    assert len(gpu.splitlines()) == 4 and all('L4' in line for line in gpu.splitlines()), 'Expected 4x NVIDIA L4'

    wheel_src = KI / 'datasets' / WHEELHOUSE_DATASET
    if not list(wheel_src.rglob('*.whl')):
        wheel_src = locate([KI / WHEELHOUSE_DATASET.split('/')[1]], '.')
    assert list(wheel_src.rglob('*.whl')), 'Wheelhouse not attached'
    model_src = locate([KI / 'models' / MODEL_HANDLE, KI / 'models' / MODEL_HANDLE.replace('/other/', '/Other/')],
                       'config.json')
    offline_src = locate([KI / 'datasets' / OFFLINE_DATASET, KI / OFFLINE_DATASET.split('/')[1]],
                         'wheels-manifest.json')
    adapter_ds = locate([KI / 'datasets' / ADAPTER_DATASET, KI / ADAPTER_DATASET.split('/')[1]],
                        ADAPTER_PREFIX + 'adapter_config.json')
    runtime_sha = hashlib.sha256((offline_src / 'offline_runtime.py').read_bytes()).hexdigest()
    assert runtime_sha == OFFLINE_RUNTIME_SHA256, 'offline_runtime.py differs from the reviewed version'

    # The dataset stores the adapter flat; the probe wants a PEFT directory.
    src = OUT / 'adapter_src_r32'
    src.mkdir()
    for name in ('adapter_config.json', 'adapter_model.safetensors'):
        (src / name).symlink_to(adapter_ds / (ADAPTER_PREFIX + name))
    record['adapter_config'] = json.loads((src / 'adapter_config.json').read_text())
    record['adapter_bytes'] = (src / 'adapter_model.safetensors').stat().st_size
    save_record()

    sys.path.insert(0, str(offline_src))
    import offline_runtime
    print('SETUP offline_runtime (competition wheelhouse + offline wheels; no network)', flush=True)
    t0 = time.monotonic()
    PY = offline_runtime.setup(wheel_src, offline_src, OUT / 'runtime', content=CONTENT)
    record['install_minutes'] = round((time.monotonic() - t0) / 60, 1)
    record['python'] = PY
    save_record()

    probe = OUT / 'probe.py'
    probe.write_text(PROBE_SOURCE)
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    with open(OUT / 'probe.log', 'w') as log:
        proc = subprocess.Popen([PY, '-u', str(probe), '--model', str(model_src), '--adapter-src', str(src),
                                 '--out', str(OUT)], stdout=log, stderr=subprocess.STDOUT, env=env,
                                start_new_session=True)
        deadline = time.monotonic() + PROBE_CAP_MINUTES * 60
        while proc.poll() is None:
            time.sleep(20)
            if time.monotonic() > deadline:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                record['cutoff'] = True
                break
    record['probe_returncode'] = proc.returncode
    result = json.loads((OUT / 'result.json').read_text()) if (OUT / 'result.json').exists() else {}
    record['verdict'] = result.get('verdict', {'label': 'INCONCLUSIVE', 'error': 'no result.json'})
except BaseException:
    record['verdict'] = {'label': 'ERROR'}
    (OUT / 'error.txt').write_text(traceback.format_exc())
    traceback.print_exc()
finally:
    record['finished_unix'] = time.time()
    record['session_minutes'] = round((time.monotonic() - START) / 60, 1)
    save_record()
    print('VERDICT', json.dumps(record.get('verdict')), record.get('session_minutes'), 'min', flush=True)
    # Exit 0 so Kaggle keeps the output; the verdict carries success or failure.
