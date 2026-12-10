"""Kaggle notebook bench: real vLLM on L4x4, official evaluator, our bundles.

Executed by bench_entry_gemma.py (the notebook cell's entry point) when bench_config.json has no
"mode" or "mode": "bench".

Reads bench_config.json next to this file. Writes /kaggle/working/bench/summary.json
(per-task results plus vLLM metric deltas) and per-bundle results/traces.
"""

import asyncio
import concurrent.futures
import glob
import hashlib
import importlib.metadata as package_metadata
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def resolve_model(config, input_root):
    """Keep model files, declared variant and scorer-required overrides together."""
    prefix = 'google/gemma-4/other/'
    default = prefix + 'gemma-4-31b-it-qat-w4a16-ct/2'
    handles = {prefix + f'gemma-4-{size}-it-qat-w4a16-ct/2'
               for size in ('31b', '12b', 'e4b', 'e2b')}
    handle = config.get('model_handle', default)
    if handle not in handles:
        raise ValueError(f'Unsupported pinned competition model handle: {handle}')
    extra = list(config.get('vllm_extra_args', []))
    if '/gemma-4-12b-' in handle and not config.get('_external_server'):
        if any(arg.split('=', 1)[0] == '--hf-overrides' for arg in extra):
            raise ValueError('12B architecture override is supplied by the scorer mapping; remove the duplicate.')
        extra += ['--hf-overrides', '{"architectures": ["Gemma4ForCausalLM"], "model_type": "gemma4"}']
    return Path(input_root) / 'models' / handle, extra


INPUT_ROOT = Path(os.environ.get('GEMMA_BENCH_INPUT_ROOT', '/kaggle/input'))
BENCH = (Path(os.environ['GEMMA_BENCH_DIR']) if os.environ.get('GEMMA_BENCH_DIR')
         else Path(glob.glob(str(INPUT_ROOT / '**/bench_entry_gemma.py'), recursive=True)[0]).parent)
CFG = json.loads(Path(os.environ.get('GEMMA_BENCH_CONFIG', str(BENCH / 'bench_config.json'))).read_text())
DATA_DIR = INPUT_ROOT / 'competitions/gemma-4-developer-agent'
MODEL_PATH, effective_model_args = resolve_model(CFG, INPUT_ROOT)
if 'model_handle' in CFG:
    CFG = {**CFG, 'vllm_extra_args': effective_model_args}
OUT = Path(os.environ.get('GEMMA_BENCH_OUT', '/kaggle/working/bench'))
OUT.mkdir(parents=True, exist_ok=True)
SUMMARY = OUT / 'summary.json'
summary = {'config': CFG, 'started': time.time(), 'env': {}, 'server': {}, 'runs': []}

HELDOUT = CFG.get('task_source', 'competition') == 'heldout'
if CFG.get('task_source', 'competition') not in ('competition', 'heldout'):
    raise ValueError('Unknown task_source')
if HELDOUT or CFG.get('patch_validation'):
    sys.path.insert(0, os.environ.get('GEMMA_BENCH_CODE_DIR', str(BENCH)))
    os.environ.setdefault('GEMMA_BENCH_INPUT_ROOT', str(INPUT_ROOT))
    import bench_heldout
    DATA_DIR = bench_heldout.data_directory(CFG, INPUT_ROOT)
    if CFG.get('patch_validation') and (CFG.get('_heldout_worker') or not HELDOUT):
        bench_heldout.patch_worker(CFG, DATA_DIR, OUT)
        raise SystemExit(0)
    if HELDOUT and not CFG.get('_heldout_worker'):
        heldout_routes = bench_heldout.prepare_environments(
            DATA_DIR, CFG, CFG.get('heldout_work', '/content/heldout-runtime'), sys.executable)
        if CFG.get('patch_validation'):
            result = bench_heldout.execute_groups(CFG, BENCH, DATA_DIR, OUT, heldout_routes)
            raise SystemExit(1 if result.get('errors') else 0)


def save():
    SUMMARY.write_text(json.dumps(summary, indent=2, default=str))


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


runtime_packages = {name: package_metadata.version(name) for name in
                    ('vllm', 'torch', 'swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm', 'transformers')}
summary['env'] = {'python': sys.version, 'executable': sys.executable,
                  'gpus': sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader'),
                  'packages': '\n'.join(f'{name} {version}' for name, version in runtime_packages.items()),
                  'package_versions': runtime_packages,
                  'model_handle': str(MODEL_PATH.relative_to(INPUT_ROOT / 'models')),
                  'model_config_sha256': hashlib.sha256((MODEL_PATH / 'config.json').read_bytes()).hexdigest()}
print(json.dumps(summary['env'], indent=1), flush=True)
save()

import litellm
import torch
from adk_submission import VllmConfig, VllmServer, discover_adapters
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps._configs import EventsCompactionConfig
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, EvalConfig, build_submission_limits
from swegemma.evaluate import Evaluator
from swegemma.models import load_tasks
try:
    from swegemma.models.discovery import validate_single_declared_model
except ImportError:  # swegemma >= 0.2.11 moved declared-model discovery into adk_submission
    from adk_submission.discovery import discover_declared_models

    def validate_single_declared_model(path):
        found = sorted({m.strip() for m in discover_declared_models(path)})
        if len(found) != 1:
            raise SystemExit(f'expected exactly one declared model, got {found}')
        return found[0]

litellm.drop_params = True

# Rebuild bundles from the flat dataset files (<bundle>__<path, with -SLASH- for />) in a writable place.
AGENTS = Path(os.environ.get('GEMMA_BENCH_AGENTS', '/kaggle/working/agents'))
for name in CFG['bundles']:
    dst = AGENTS / name
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for src in BENCH.glob(f'{name}__*'):
        target = dst / src.name.split('__', 1)[1].replace('-SLASH-', '/')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, target)

# Optional trained adapters from another attached dataset (e.g. raydestar/gemma-lora-adapters, flat files
# "<prefix>__adapter_config.json" / "<prefix>__adapter_model.safetensors"):
#   "adapter_sources": {"<bundle>": {"<adapter name in agent.yaml>": "<prefix>"}}
for name, spec in CFG.get('adapter_sources', {}).items():
    for aname, prefix in spec.items():
        dst = AGENTS / name / 'adapters' / aname
        dst.mkdir(parents=True, exist_ok=True)
        for fname in ('adapter_config.json', 'adapter_model.safetensors'):
            hits = sorted(glob.glob(f'{INPUT_ROOT}/**/{prefix}__{fname}', recursive=True) or glob.glob(f'/kaggle/input/**/{prefix}__{fname}', recursive=True))
            if not hits:
                raise SystemExit(f'adapter file {prefix}__{fname} not found under /kaggle/input')
            shutil.copy(hits[0], dst / fname)
            with (dst / fname).open('rb') as adapter_file:
                actual_hash = hashlib.file_digest(adapter_file, 'sha256').hexdigest()
            expected_hash = CFG.get('adapter_sha256', {}).get(name, {}).get(aname, {}).get(fname)
            if expected_hash and actual_hash != expected_hash:
                raise ValueError(f'Adapter bytes changed for {name}/{aname}/{fname}; preserve the frozen study.')
            summary.setdefault('adapter_input_sha256', {}).setdefault(name, {}).setdefault(aname, {})[fname] = actual_hash
save()

first = AGENTS / CFG['bundles'][0]
declared = validate_single_declared_model(first)
for name in CFG['bundles']:
    if validate_single_declared_model(AGENTS / name) != MODEL_PATH.parent.name:
        raise ValueError(f'Bundle {name} does not declare the configured model variant; one model per bench.')
# Each bundle sees only its own adapters; the server loads all of them (an adapter vs no-adapter pair needs both).
bundle_adapters = {name: discover_adapters(str(AGENTS / name), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
                   for name in CFG['bundles']}
adapters = bundle_adapters[CFG['bundles'][0]]
adapters = type(adapters)(adapters={k: v for m in bundle_adapters.values() for k, v in m.adapters.items()})
summary_adapters = {name: sorted(m.adapters) for name, m in bundle_adapters.items()}

if CFG.get('_external_server'):
    server = None
    summary['server'] = {**CFG['_external_server'], 'shared': True}
    models = bench_heldout.external_registry(CFG['_external_server'],
        [declared, 'gemma-4-31b-it-qat-w4a16-ct'], list(adapters.adapters))
else:
    t0 = time.time()
    # Starter notebook settings, plus the scorer's documented enable_thinking default.
    server = VllmServer(VllmConfig(
        model=str(MODEL_PATH), port=8000, host='127.0.0.1',
        tool_call_parser='gemma4', reasoning_parser='gemma4',
        default_chat_template_kwargs={'enable_thinking': True},
        max_model_len=32768,
        dtype='bfloat16' if torch.cuda.is_bf16_supported() else 'auto',
        gpu_memory_utilization=0.90, enable_auto_tool_choice=True,
        enable_lora=True, max_loras=8, max_lora_rank=128,
        tensor_parallel_size=4 if torch.cuda.device_count() >= 4 else 1,
        startup_timeout=60 * 20,
        # Optional "vllm_extra_args" (default none): e.g. ["--no-async-scheduling"] for the Colab A100, where vLLM froze.
        extra_args=list(CFG.get('vllm_extra_args', [])),
    ), adapter_manifest=adapters)
    summary['vllm_extra_args'] = list(CFG.get('vllm_extra_args', []))
    server.start()
    summary['server'] = {'startup_seconds': round(time.time() - t0, 1), 'base_url': server.base_url}
    print('vLLM ready in', summary['server']['startup_seconds'], 's', flush=True)
    save()
    models = server.create_model_registry(aliases=[declared, 'gemma-4-31b-it-qat-w4a16-ct'],
                                          model_prefix='openai/', api_key='EMPTY')

if HELDOUT and not CFG.get('_heldout_worker'):
    try:
        child_config = {**CFG, '_bench_deadline': time.time() + CFG['max_bench_minutes'] * 60}
        grouped = bench_heldout.execute_groups(child_config, BENCH, DATA_DIR, OUT, heldout_routes,
            server={'base_url': server.base_url, 'model': getattr(server, 'effective_model_path', str(MODEL_PATH))})
        summary.update(runs=grouped['runs'], groups=grouped['groups'], finished=grouped['finished'])
        if grouped.get('errors'):
            summary['errors'] = grouped['errors']
        save()
    finally:
        server.stop() if hasattr(server, 'stop') else None
    print('bench done:', SUMMARY, flush=True)
    raise SystemExit(1 if summary.get('errors') else 0)



def metrics():
    # A frozen vLLM server (Colab A100, 2026-10-11) timed out here and the TimeoutError ended the whole bench before
    # the hung rows were recorded; an empty reading keeps the run going and the rows on record.
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/metrics', timeout=10) as r:
            body = r.read().decode()
    except OSError as exc:
        print('metrics unavailable:', exc, flush=True)
        return {}
    totals = {}
    for line in body.splitlines():
        if line.startswith('vllm:'):
            parts = line.split()
            name = parts[0].split('{')[0]
            try:
                totals[name] = totals.get(name, 0.0) + float(parts[-1])
            except ValueError:
                pass
    return totals


def run_sync(fn):
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(fn())).result()


# Optional: the official wheels lack some test-only packages (inline_snapshot, dirty_equals, ...),
# which blocks ~35 FastAPI tasks at collection. Deviation from the official set; recorded in the summary.
WHEELS = None if HELDOUT else DATA_DIR / 'wheels'
supplemental = sorted(BENCH.glob('wheel__*.wheelbin'))
if not HELDOUT and CFG.get('supplemental_wheels') and supplemental:
    merged = Path('/kaggle/working/wheels_merged')
    merged.mkdir(parents=True, exist_ok=True)
    for w in WHEELS.glob('*.whl'):
        if not (merged / w.name).exists():
            (merged / w.name).symlink_to(w)
    for w in supplemental:
        shutil.copy(w, merged / (w.name[len('wheel__'):-len('.wheelbin')] + '.whl'))
    WHEELS = merged
    # The subprocess sandbox's venv uses system site-packages, so tests import from this environment,
    # not from wheels_dir (bench run 10 still failed with "No module named 'dirty_equals'").
    pip = subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-index', '--no-deps', '--quiet',
                          *[str(merged / (w.name[len('wheel__'):-len('.wheelbin')] + '.whl')) for w in supplemental]],
                         capture_output=True, text=True)
    summary['wheels_pip'] = {'returncode': pip.returncode, 'stderr': pip.stderr[-2000:]}
summary['wheels'] = {'dir': str(WHEELS), 'supplemental': [w.name for w in supplemental] if WHEELS is not None and WHEELS != DATA_DIR / 'wheels' else []}
save()

tasks = {t.instance_id: t for t in load_tasks(DATA_DIR / 'tasks.jsonl')}
deadline = CFG.get('_bench_deadline', time.time() + CFG['max_bench_minutes'] * 60)
# Optional: run each task's arms at the same time (both see the same load, so pairing stays fair). Per-call
# latency rises under concurrency, so time_scale stretches max_time_minutes to keep hosted-equivalent turns;
# calibrate it from s/request in a concurrent run vs the single-stream ~8-9 s/request.
CONCURRENCY = int(CFG.get('concurrency', 1))
TIME_SCALE = float(CFG.get('time_scale', 1.0))
summary['concurrency'], summary['time_scale'] = CONCURRENCY, TIME_SCALE
summary['adapters'] = summary_adapters
evaluators = {}
for name in CFG['bundles']:
    bundle = AGENTS / name
    ev = json.loads(json.dumps(__import__('yaml').safe_load((bundle / 'eval_config.yaml').read_text())))
    ev = ev.get('evaluation', ev)
    limits, gen_constraints = build_submission_limits()
    evaluators[name] = Evaluator(EvalConfig(
        tasks_path=DATA_DIR / 'tasks.jsonl', snapshots_dir=DATA_DIR / 'snapshots',
        results_dir=OUT / 'results' / name, submission_dir=bundle, models=models,
        sandbox='subprocess',
        timeout_seconds=ev.get('timeout_seconds'), max_time_minutes=ev.get('max_time_minutes') * TIME_SCALE,
        max_tool_calls=ev.get('max_tool_calls'), max_turns=ev.get('max_turns'),
        limits=limits, generation_constraints=gen_constraints, adapter_manifest=bundle_adapters[name],
        # HARNESS_README section 7.2: the scoring path's context management.
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=2,
                                                        token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA_DIR / 'graphs'), embeddings_dir=str(DATA_DIR / 'embeddings'),
        wheels_dir=WHEELS, verbose=False,
    ))

def evaluate_one(name, evaluator, idx, task_id):
    start = time.time()
    try:
        result = run_sync(lambda: evaluator.evaluate_task(task=tasks[task_id], task_index=idx,
                                                          total_tasks=len(CFG['tasks'])))
        row = {k: getattr(result, k, None) for k in (
            'resolved', 'status', 'duration_seconds', 'total_tokens', 'total_llm_calls',
            'tool_calls', 'test_exit_code', 'error_message', 'trace_path')}
        row['patch_chars'] = len(result.agent_patch or '')
        row['patch'] = result.agent_patch or ''
        row['test_output_tail'] = (result.test_output or '')[-3000:]
    except Exception as exc:  # keep going; record the failure
        row = {'exception': f'{type(exc).__name__}: {exc}'}
    row.update(bundle=name, task=task_id, wall_seconds=round(time.time() - start, 1))
    return row


def record(rows, before, after):
    delta = {k: after.get(k, 0) - before.get(k, 0) for k in after if after.get(k, 0) != before.get(k, 0)}
    for row in rows:
        # Concurrent arms share one metrics window, so the delta covers both (marked shared).
        row['vllm_delta'] = delta
        row['vllm_delta_shared'] = len(rows) > 1
        gen = delta.get('vllm:generation_tokens_total', 0)
        print(f"[{row['bundle']}] {row['task']}: resolved={row.get('resolved')} wall={row['wall_seconds']}s "
              f"llm_calls={row.get('total_llm_calls')} tools={row.get('tool_calls')} gen_tokens={gen:.0f} "
              f"err={str(row.get('error_message') or row.get('exception') or '')[:80]}", flush=True)
        summary['runs'].append(row)
    save()


async def _evaluate_async(name, evaluator, idx, task_id):
    start = time.time()
    if time.time() > deadline:
        return {'bundle': name, 'task': task_id, 'skipped': 'bench time cap'}
    try:
        result = await evaluator.evaluate_task(task=tasks[task_id], task_index=idx, total_tasks=len(CFG['tasks']))
        row = {k: getattr(result, k, None) for k in (
            'resolved', 'status', 'duration_seconds', 'total_tokens', 'total_llm_calls',
            'tool_calls', 'test_exit_code', 'error_message', 'trace_path')}
        row['patch_chars'] = len(result.agent_patch or '')
        row['patch'] = result.agent_patch or ''
        row['test_output_tail'] = (result.test_output or '')[-3000:]
    except Exception as exc:  # keep going; record the failure
        row = {'exception': f'{type(exc).__name__}: {exc}'}
    row.update(bundle=name, task=task_id, wall_seconds=round(time.time() - start, 1))
    return row


async def _run_parallel(width):
    """Optional "task_parallel" > 1 (Colab bench, 2026-10-11): several tasks at once in one event loop, the way the
    swegemma CLI's --concurrency does it. Both arms of a task are admitted together (coroutines start in task order),
    so paired arms see the same load; per-row vLLM deltas are not meaningful here, so the run records one window."""
    sem = asyncio.Semaphore(width * len(evaluators))

    async def one(idx, task_id, name, ev):
        async with sem:
            row = await _evaluate_async(name, ev, idx, task_id)
        summary['runs'].append(row)
        save()
        if 'skipped' not in row:
            print(f"[{name}] {task_id}: resolved={row.get('resolved')} wall={row['wall_seconds']}s "
                  f"llm_calls={row.get('total_llm_calls')} tools={row.get('tool_calls')} "
                  f"err={str(row.get('error_message') or row.get('exception') or '')[:80]}", flush=True)

    jobs = []
    for idx, task_id in enumerate(CFG['tasks'], start=1):
        order = list(evaluators.items())
        order = order if idx % 2 else order[::-1]
        jobs += [one(idx, task_id, name, ev) for name, ev in order]
    await asyncio.gather(*jobs)


TASK_PARALLEL = int(CFG.get('task_parallel', 1))
summary['task_parallel'] = TASK_PARALLEL
if TASK_PARALLEL > 1:
    window_before = metrics()
    asyncio.run(_run_parallel(TASK_PARALLEL))
    window = {k: metrics().get(k, 0) - window_before.get(k, 0) for k in window_before}
    summary['vllm_window'] = {k: v for k, v in window.items() if v}
    n_req = window.get('vllm:e2e_request_latency_seconds_count', 0)
    if n_req:
        summary['mean_request_seconds'] = round(window.get('vllm:e2e_request_latency_seconds_sum', 0) / n_req, 2)
    print('mean s/request:', summary.get('mean_request_seconds'), flush=True)

# Task-outer, bundle-inner: if the time cap hits, every finished task stays paired.
# Alternate bundle order per task so neither arm always gets vLLM's warm prefix cache.
for idx, task_id in enumerate(CFG['tasks'] if TASK_PARALLEL <= 1 else [], start=1):
    order = list(evaluators.items())
    order = order if idx % 2 else order[::-1]
    if time.time() > deadline:
        for name, _ in order:
            summary['runs'].append({'bundle': name, 'task': task_id, 'skipped': 'bench time cap'})
        save()
        continue
    if CONCURRENCY >= 2:
        before = metrics()
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(order)) as pool:
            futures = [pool.submit(evaluate_one, name, ev, idx, task_id) for name, ev in order]
            rows = [f.result() for f in futures]
        record(rows, before, metrics())
    else:
        for name, evaluator in order:
            if time.time() > deadline:
                summary['runs'].append({'bundle': name, 'task': task_id, 'skipped': 'bench time cap'})
                save()
                continue
            before = metrics()
            record([evaluate_one(name, evaluator, idx, task_id)], before, metrics())

summary['finished'] = time.time()
save()
server.stop() if hasattr(server, 'stop') else None
print('bench done:', SUMMARY, flush=True)
