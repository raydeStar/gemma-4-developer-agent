"""Stage an N-arm (2-4) Colab screen on the swing-task subset (or full54), ready to publish. No hand edits.

Usage:
  python eval/dev-loop/prepare_screen.py --baseline ext-budgetaware-v2 --candidates candA candB \
      --out 20261018/screen-candA-candB [--tasks swing20|full54|t1,t2,...] [--canaries] [--repeat-baseline] \
      [--time-scale X] [--no-gpu-adjust] [--label L]
      [--adapter BUNDLE=NAME=PREFIX ... --adapter-dataset owner/slug (--adapter-local DIR | --adapter-sha FILE)]

What it writes under eval/dev-loop/<out>/ (or an absolute --out):
  dataset/  common bench files from the last good full54 dataset + flattened bundles; queue.json and
            bench_config.json with the task list, bundles, concurrency=N, time_scale; launch.py with the label
            (and, by default, the GPU-aware time_scale selector); members.json hashed last.
  boot.py   the one-cell Colab launcher, pinned to the new launch.py hash.
Evidence: launch.py's capture()/release_cap() are replaced by launch_evidence.py: a small snapshot (summaries, status,
log tails) every 20 min and first thing at capture, then the full zip without adapter weights/large files, all to a
per-run private dataset raydestar/gemma-bench-<sha256(label)[:10]> (screen_report.py --fetch <label> reads it).
The label therefore must be new: the CLI refuses a label already staged under eval/dev-loop.
Adapters: --adapter BUNDLE=NAME=PREFIX (repeatable) loads <PREFIX>__adapter_config.json/__adapter_model.safetensors
from --adapter-dataset into BUNDLE's adapters/NAME (BUNDLE's agent.yaml must say `adapter: NAME`). Hashes are pinned
from --adapter-local DIR (hashed here) and/or --adapter-sha FILE (sha256sum lines or JSON {filename: sha256}).
Then prints the publish command and the boot cell. prepare_full54_pair.py is unchanged.

Concurrency: bench_main_gemma.py treats concurrency >= 2 as "run all of a task's arms at once" (a thread pool of
len(bundles) workers per task), so N arms really run concurrently; tasks stay sequential (task_parallel 1).

time_scale default = 0.61 (hosted-cap emulation, calibrated on A100-40GB at N=2: ext-budgetaware-v2 12/54 = hosted 0.22)
x latency_correction(N), from the per-call latency model in LATENCY below. Concurrency 3/4 has never been run on the
Colab bench, so the correction is an interpolation between measured N=2 and 6-stream windows: an ESTIMATE.
screen_report.py prints the measured per-call latency so the first N=3 run checks it.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen_report import evidence_slug  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / 'eval/dev-loop/20261014-morning/full54b-v5d-vs-v5c'
OLD_LABEL = "LABEL='structural-full54-v5d-vs-v5c-20261014'"
TASKS_FILE = Path(__file__).resolve().parent / 'screen_tasks.json'
HOSTED_TIME_SCALE = 0.61
EVIDENCE_FILE = Path(__file__).resolve().parent / 'launch_evidence.py'
EVIDENCE_PLACEHOLDER = "EVIDENCE_DATASET='raydestar/gemma-bench-UNSET'"
BENCH_DOWNLOAD = "    subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-p',str(stage),'--unzip','-q'],check=True)\n"
BENCH_DOWNLOAD_ROBUST = """    if subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-p',str(stage),'--unzip','-q']).returncode or not (stage/'members.json').is_file():
        print('BENCH_DOWNLOAD archive unavailable; fetching members one by one',flush=True)
        def _one(name):
            for attempt in range(6):
                if subprocess.run(['kaggle','datasets','download',BENCH_DATASET,'-f',name,'-p',str(stage),'-q','--force']).returncode==0 and (stage/name).is_file():
                    return
                time.sleep(min(300,30*2**attempt))
            raise RuntimeError('Could not fetch bench member '+name)
        _one('members.json')
        for _name in json.loads((stage/'members.json').read_text()):
            _one(_name)
"""
# The common launch.py region replaced by launch_evidence.py: release_cap() and capture().
EVIDENCE_START, EVIDENCE_END = 'def release_cap():\n', 'def read_progress(directory):\n'
THREAD_ANCHOR = 'threading.Thread(target=release_cap,daemon=True).start()\n'
PHASE_ANCHOR = "        print('PHASE_START',"
ADAPTER_FLAG = 'WITH_ADAPTERS=False\n'
ADAPTER_DOWNLOAD = ("    kdl(['datasets', 'download', 'raydestar/gemma-lora-adapters'], "
                    "K / 'datasets/raydestar/gemma-lora-adapters')\n")
# Held-out groups run bench_main_gemma.py unpatched (GEMMA_BENCH_INPUT_ROOT=/content/kaggle_input), so the adapter
# glob must use INPUT_ROOT (fix first applied by hand on 2026-10-17).
ADAPTER_GLOB = "            hits = sorted(glob.glob(f'/kaggle/input/**/{prefix}__{fname}', recursive=True))\n"
ADAPTER_GLOB_FIX = ("            hits = sorted(glob.glob(f'{INPUT_ROOT}/**/{prefix}__{fname}', recursive=True) or "
                    "glob.glob(f'/kaggle/input/**/{prefix}__{fname}', recursive=True))\n")
ADAPTER_FILES = ('adapter_config.json', 'adapter_model.safetensors')

# Per-call latency model, fitted 2026-10-17 from vLLM counters in our own summaries (timing metadata only).
#  ITL (ms) on A100-40GB vs mean concurrent LLM streams c: 17.09 + 5.11c. Anchors: v2-hostedcap N=2 per-task windows
#    (c 1.60, ITL 25.4 ms, 54 windows) and LoRA gen-a/gen-b 6-stream group windows (c 5.36, ITL 44.5 ms, 404 windows).
#  Prefill (s/request): 0.291 + 0.195c from the same windows (0.63 s at N=2, 1.33 s at 6 streams).
#  311 generated tokens/request, LLM share of agent time 0.95 (v2-hostedcap).
#  Active-stream ratio vs N=2 (mean of sum(arm agent time)/max(arm wall), bootstrapped from that run's per-task
#    walls): N=3 1.469, N=4 1.932.
#  A100-80GB vs 40GB: per-call 0.894 at c=1.5 (seven A100-80 full54 runs: ITL 22.1 ms), i.e. 0.90 on agent time.
#  Caveat: A100-80 within-run slope is only 1.76 ms/stream (c 1-2); with that slope N=3 would be 1.06, not 1.15.
LATENCY = {'c2': 1.60, 'itl_ms': (17.09, 5.11), 'prefill_s': (0.291, 0.195), 'tokens_per_call': 311,
           'llm_share': 0.95, 'active_ratio': {2: 1.0, 3: 1.469, 4: 1.932}, 'gpu80_factor': 0.90}

# Inserted into launch.py after the phase config is read: picks time_scale by the GPU actually assigned.
LAUNCH_ANCHOR = "        config=queue['configs'][phase]\n"
LAUNCH_PATCH = """        by_gpu=config.pop('time_scale_by_gpu',None)
        if by_gpu:
            hits=[k for k in by_gpu if k in gpu]
            assert len(hits)==1, f'No unique time_scale for GPU {gpu}: {by_gpu}'
            config['time_scale']=by_gpu[hits[0]]
            config['time_scale_gpu']=hits[0]
            print('TIME_SCALE',hits[0],config['time_scale'],flush=True)
"""


def latency_correction(n, model=LATENCY):
    """Agent-time stretch for N concurrent arms relative to the N=2 calibration (1.0 at N=2)."""
    c2 = model['c2']
    c = c2 * model['active_ratio'][n]

    def per_call(conc):
        return (model['prefill_s'][0] + model['prefill_s'][1] * conc
                + model['tokens_per_call'] * (model['itl_ms'][0] + model['itl_ms'][1] * conc) / 1000)

    share = model['llm_share']
    return share * per_call(c) / per_call(c2) + (1 - share)


def default_time_scales(n):
    base = round(HOSTED_TIME_SCALE * latency_correction(n), 3)
    return {'40GB': base, '80GB': round(base * LATENCY['gpu80_factor'], 3)}


def resolve_tasks(spec, canaries, full54):
    table = json.loads(TASKS_FILE.read_text())
    if spec == 'swing20':
        tasks = list(table['swing20'])
    elif spec == 'full54':
        tasks = list(full54)
    else:
        tasks = [t.strip() for t in spec.split(',') if t.strip()]
    if canaries:
        tasks += [t for t in table['canaries'] if t not in tasks]
    unknown = [t for t in tasks if t not in full54]
    if unknown or len(set(tasks)) != len(tasks) or not tasks:
        raise SystemExit(f'Bad task list (unknown {unknown}, or duplicates/empty)')
    if spec != 'full54' and set(tasks) & set(table['flagged']):
        raise SystemExit(f'Flagged task in screen list: {sorted(set(tasks) & set(table["flagged"]))}')
    order = {t: i for i, t in enumerate(full54)}
    return sorted(tasks, key=order.__getitem__)


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        raise SystemExit(f'{what}: anchor changed; refusing to patch')
    return text.replace(old, new)


def evidence_patch(launch, slug):
    """Splice launch_evidence.py over the common launch.py's release_cap()/capture() and start its checkpoints."""
    block = EVIDENCE_FILE.read_text(encoding='utf-8')
    block = replace_once(block, EVIDENCE_PLACEHOLDER, f"EVIDENCE_DATASET='{slug}'", 'launch_evidence.py')
    if launch.count(EVIDENCE_START) != 1 or launch.count(EVIDENCE_END) != 1:
        raise SystemExit('launch.py capture anchors changed; refusing to patch')
    head, rest = launch.split(EVIDENCE_START)
    old, tail = rest.split(EVIDENCE_END)
    if 'def capture():' not in old or 'gemma-colab-bench' not in old:
        raise SystemExit('launch.py capture region is not the expected one')
    launch = head + block + '\n\n' + EVIDENCE_END + tail
    launch = replace_once(launch, THREAD_ANCHOR,
                          THREAD_ANCHOR + 'threading.Thread(target=checkpoint_loop,daemon=True).start()\n', 'thread')
    return replace_once(launch, PHASE_ANCHOR, '        FINAL.clear()\n' + PHASE_ANCHOR, 'PHASE_START')


def read_sha_file(path):
    """{flat filename: sha256} from sha256sum output or a JSON object."""
    text = Path(path).read_text(encoding='utf-8')
    try:
        table = json.loads(text)
    except ValueError:
        table = {}
        for line in text.splitlines():
            if line.strip():
                digest, name = line.split(None, 1)
                table[Path(name.strip().lstrip('*')).name] = digest
    for name, digest in table.items():
        if not re.fullmatch(r'[0-9a-f]{64}', str(digest)):
            raise SystemExit(f'Bad sha256 for {name} in {path}')
    return table


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_adapters(specs, arms, root, dataset, local=None, sha_file=None):
    """(adapter_sources, adapter_sha256) for queue/bench config, after checking bundles and pinning both files."""
    def declared(source):
        return re.findall(r'^adapter:\s*(\S+)\s*$', (root / 'submissions' / source / 'agent.yaml')
                          .read_text(encoding='utf-8'), re.M)

    named = {spec.split('=')[0] for spec in specs}
    for alias, source in arms:  # a declared adapter nobody supplies fails on the GPU; fail here instead
        if declared(source) and alias not in named:
            raise SystemExit(f'{alias} declares adapter {declared(source)} but no --adapter supplies it')
    if not specs:
        if dataset or local or sha_file:
            raise SystemExit('--adapter-dataset/--adapter-local/--adapter-sha need --adapter')
        return None, None
    if not dataset or not re.fullmatch(r'[a-z0-9-]+/[a-z0-9-]+', dataset):
        raise SystemExit(f'--adapter needs --adapter-dataset owner/slug, got {dataset!r}')
    if not (local or sha_file):
        raise SystemExit('Pin adapter bytes: pass --adapter-local DIR and/or --adapter-sha FILE')
    pinned = read_sha_file(sha_file) if sha_file else {}
    sources, hashes, arm_source = {}, {}, dict(arms)
    for spec in specs:
        parts = spec.split('=')
        if len(parts) != 3 or not all(parts):
            raise SystemExit(f'--adapter wants BUNDLE=NAME=PREFIX, got {spec!r}')
        bundle, name, prefix = parts
        if bundle not in arm_source:
            raise SystemExit(f'Adapter bundle {bundle} is not an arm ({list(arm_source)})')
        if name in sources.get(bundle, {}):
            raise SystemExit(f'Duplicate adapter {bundle}/{name}')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name + prefix):
            raise SystemExit(f'Unsafe adapter name/prefix in {spec!r}')
        src = root / 'submissions' / arm_source[bundle]
        if declared(arm_source[bundle]) != [name]:
            raise SystemExit(f'{src}/agent.yaml declares adapter {declared(arm_source[bundle])}, not [{name!r}]')
        stray = [p for p in (src / 'adapters').rglob('*') if p.is_file()] if (src / 'adapters').exists() else []
        if stray:
            raise SystemExit(f'Stray files in {src}/adapters (the adapter comes from {dataset}): {stray}')
        for fname in ADAPTER_FILES:
            flat = f'{prefix}__{fname}'
            digest = pinned.get(flat)
            if local:
                path = Path(local) / flat
                if not path.is_file():
                    raise SystemExit(f'Missing local adapter file {path}')
                actual = sha256_file(path)
                if digest and digest != actual:
                    raise SystemExit(f'{flat}: --adapter-sha {digest} != local {actual}')
                digest = actual
            if not digest:
                raise SystemExit(f'No sha256 for {flat}')
            hashes.setdefault(bundle, {}).setdefault(name, {})[fname] = digest
        sources.setdefault(bundle, {})[name] = prefix
    return sources, hashes


def default_label(names, tasks):
    n = len(names)
    return f'screen{n}-{tasks if "," not in tasks else "custom"}-' + '-vs-'.join(names[1:] + names[:1])


def flatten(source, alias, stage, root):
    src = root / 'submissions' / source
    if not src.is_dir():
        raise SystemExit(f'No bundle {src}')
    for path in sorted(src.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            shutil.copy2(path, stage / (alias + '__' + path.relative_to(src).as_posix().replace('/', '-SLASH-')))


def stage(baseline, candidates, out, tasks='swing20', canaries=False, repeat_baseline=False, time_scale=None,
          gpu_adjust=True, label=None, root=ROOT, common=COMMON, parser_check=True, adapters=(),
          adapter_dataset=None, adapter_local=None, adapter_sha=None):
    arms = [(baseline, baseline)] + [(c, c) for c in candidates]
    if repeat_baseline:
        arms.append((baseline + '-rep', baseline))
    names = [a for a, _ in arms]
    n = len(arms)
    if not 2 <= n <= 4:
        raise SystemExit(f'Need 2-4 arms, got {n}')
    if len(set(names)) != n:
        raise SystemExit(f'Duplicate arm names: {names}')
    if parser_check:
        sources = sorted({str(root / 'submissions' / s) for _, s in arms})
        if subprocess.run([sys.executable, str(root / 'dev/check_parser_safety.py'), *sources]).returncode:
            raise SystemExit('Parser-safety check failed')

    adapter_sources, adapter_sha256 = resolve_adapters(list(adapters), arms, root, adapter_dataset,
                                                       adapter_local, adapter_sha)

    queue = json.loads((common / 'dataset/queue.json').read_text())
    full54 = queue['configs']['full54']['tasks']
    task_list = resolve_tasks(tasks, canaries, full54)
    if time_scale is not None:
        scales, gpu_adjust = {'40GB': time_scale, '80GB': time_scale}, False
    else:
        scales = default_time_scales(n)
    label = label or default_label(names, tasks)

    target = Path(out) if Path(out).is_absolute() else root / 'eval/dev-loop' / out
    data = target / 'dataset'
    data.mkdir(parents=True, exist_ok=False)
    for path in (common / 'dataset').iterdir():
        if path.is_file() and '__' not in path.name and path.name != 'members.json':
            shutil.copy2(path, data / path.name)
    for alias, source in arms:
        flatten(source, alias, data, root)

    config = queue['configs']['full54']
    config.update(tasks=task_list, bundles=names, concurrency=n, task_parallel=1, time_scale=scales['40GB'])
    if gpu_adjust:
        config['time_scale_by_gpu'] = scales
    if adapter_sources:
        config.update(adapter_sources=adapter_sources, adapter_sha256=adapter_sha256)
    copies = f' {names[-1]} is a byte-identical copy of {baseline} (in-run noise floor).' if repeat_baseline else ''
    config['note'] = (f'Screen ({tasks}{"+canaries" if canaries else ""}, {len(task_list)} tasks): '
                      f'{", ".join(names[1:])} vs {baseline}; {n} arms concurrent per task, task_parallel=1, '
                      f'time_scale {scales} (0.61 hosted-cap emulation x N-arm latency correction '
                      f'{latency_correction(n):.3f}, estimate).{copies} No promotion.')
    queue['purpose'] = config['note']
    queue['phases'] = ['full54']
    queue['configs'] = {'full54': config}
    queue['full54_tasks'] = task_list
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))

    launch = (data / 'launch.py').read_text()
    if launch.count(OLD_LABEL) != 1 or launch.count(LAUNCH_ANCHOR) != 1:
        raise SystemExit('launch.py anchors changed; refusing to patch')
    launch = launch.replace(OLD_LABEL, f"LABEL='{label}'")
    if gpu_adjust:
        launch = launch.replace(LAUNCH_ANCHOR, LAUNCH_ANCHOR + LAUNCH_PATCH)
    owner = json.loads((data / 'dataset-metadata.json').read_text())['id'].split('/')[0]
    slug = evidence_slug(label, owner)
    launch = evidence_patch(launch, slug)
    # 2026-10-20 Vertex job 4806517357155450880: Kaggle 404'd the whole-archive download of a fresh bench-dataset
    # version for hours. Fall back to per-file downloads driven by members.json (single files are served at once).
    launch = replace_once(launch, BENCH_DOWNLOAD, BENCH_DOWNLOAD_ROBUST, 'launch.py bench download')
    if adapter_sources:
        launch = replace_once(launch, ADAPTER_FLAG, 'WITH_ADAPTERS=True\n', 'launch.py WITH_ADAPTERS')
        download = (data / 'setup_download.py').read_text()
        download = replace_once(download, ADAPTER_DOWNLOAD, ADAPTER_DOWNLOAD.replace(
            'raydestar/gemma-lora-adapters', adapter_dataset), 'setup_download.py adapter dataset')
        (data / 'setup_download.py').write_text(download)
        main = (data / 'bench_main_gemma.py').read_text()
        (data / 'bench_main_gemma.py').write_text(replace_once(main, ADAPTER_GLOB, ADAPTER_GLOB_FIX,
                                                               'bench_main_gemma.py adapter glob'))
    (data / 'launch.py').write_text(launch)
    for path in data.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')

    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))
    old = hashlib.sha256((common / 'dataset/launch.py').read_bytes()).hexdigest()
    new = members['launch.py']
    boot = (common / 'boot.py').read_text()
    if boot.count(old) != 1:
        raise SystemExit('boot.py does not pin the common launch.py hash')
    boot = boot.replace(old, new)
    (target / 'boot.py').write_text(boot)
    dataset_id = json.loads((data / 'dataset-metadata.json').read_text())['id']
    return {'target': str(target), 'dataset': dataset_id, 'label': label, 'evidence_dataset': slug, 'arms': names, 'tasks': len(task_list),
            'time_scale': scales, 'gpu_adjust': gpu_adjust, 'latency_correction': round(latency_correction(n), 3),
            'adapters': adapter_sources, 'files': len(members), 'launch_sha256': new, 'boot': boot}


def staged_labels(base=ROOT / 'eval/dev-loop'):
    found = set()
    for path in base.glob('**/dataset/launch.py'):
        found.update(re.findall(r"^LABEL='([^']*)'", path.read_text(encoding='utf-8', errors='replace'), re.M))
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--baseline', required=True)
    ap.add_argument('--candidates', nargs='+', required=True)
    ap.add_argument('--out', required=True, help='eval/dev-loop/<out>, or an absolute path')
    ap.add_argument('--tasks', default='swing20', help='swing20 (default), full54, or a comma list')
    ap.add_argument('--canaries', action='store_true', help='add the 3 always-solved regression canaries')
    ap.add_argument('--repeat-baseline', action='store_true', help='add a byte-identical baseline copy as an arm')
    ap.add_argument('--time-scale', type=float, help='override the computed time_scale (disables GPU adjust)')
    ap.add_argument('--no-gpu-adjust', action='store_true', help='one time_scale for any A100 (40GB value)')
    ap.add_argument('--label', help='run label; also names the per-run evidence dataset, so it must be new')
    ap.add_argument('--adapter', action='append', default=[], metavar='BUNDLE=NAME=PREFIX')
    ap.add_argument('--adapter-dataset', help='owner/slug holding <PREFIX>__adapter_* flat files')
    ap.add_argument('--adapter-local', help='local dir with the same flat files (hashed to pin them)')
    ap.add_argument('--adapter-sha', help='sha256sum output or JSON {flat filename: sha256}')
    a = ap.parse_args(argv)
    names = [a.baseline, *a.candidates] + ([a.baseline + '-rep'] if a.repeat_baseline else [])
    label = a.label or default_label(names, a.tasks)
    if label in staged_labels():
        raise SystemExit(f'Label {label!r} is already staged; its evidence dataset would be shared. Pass a new --label.')
    info = stage(a.baseline, a.candidates, a.out, a.tasks, a.canaries, a.repeat_baseline, a.time_scale,
                 not a.no_gpu_adjust, label, adapters=a.adapter, adapter_dataset=a.adapter_dataset,
                 adapter_local=a.adapter_local, adapter_sha=a.adapter_sha)
    boot = info.pop('boot')
    print(json.dumps(info, indent=1))
    print('\n# Publish (new version of the bench dataset):')
    print(f'kaggle datasets version -p "{Path(info["target"]) / "dataset"}" -m "{info["label"]}"')
    print(f'\n# Per-run evidence (private; the run creates it): {info["evidence_dataset"]}')
    print(f'python eval/dev-loop/screen_report.py --fetch {info["label"]}')
    print('\n# Colab A100 boot cell:')
    print(boot)


if __name__ == '__main__':
    main()
