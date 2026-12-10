"""Stage the small private launch dataset for the LoRA pool (CPU controls + generation). Uploads nothing.

    python eval/lora-rft-20261016/stage_launch_dataset.py [--exclude-failed <controls verdict.json>]

Writes eval/lora-rft-20261016/dataset/ (flat files only, well under 200, so Kaggle never expands or paginates it):
  pool__*                 every non-snapshot pool file (snapshots are fetched per file by pool_fetch.py)
  v5l-a__*, v5l-b__*      two byte-identical copies of submissions/v5l-bflimits
  bench code              current dev/kaggle-bench/dataset files (bench_heldout.py with the pool extensions)
  setup_install.py, run_bench.py   byte-identical to the full54 v5l run (eval/dev-loop/full54-v5l-vs-budgetfit-20261016)
  setup_download.py, launch.py     that run's files with the pool assembly / labels substituted (asserted edits)
  control_launch.py, pool_fetch.py the CPU control and the per-file pool assembler
  controls_config.json, bench_config.json, queue.json, members.json, dataset-metadata.json
and boot_controls.py / boot_generation.py beside it: paste-in Colab cells that pin the launcher hashes.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POOL = HERE / 'pool'
PREVIOUS = ROOT / 'eval/dev-loop/full54-v5l-vs-budgetfit-20261016'
BUNDLE = ROOT / 'submissions/v5l-bflimits'
SLUG = 'raydestar/gemma-lora-rft-20261016'
MODEL = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
POOL_DIR = '/content/lora-pool'
LABEL = 'lora-rft-generation-v5l-x2-20261016'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one occurrence of {old[:60]!r}')
    return text.replace(old, new)


def interleave(task_ids):
    """Round-robin across repositories, so a time cap leaves a balanced sample rather than missing whole repos."""
    queues = defaultdict(list)
    for iid in task_ids:
        queues[iid.split('_')[0]].append(iid)
    order = []
    while any(queues.values()):
        for prefix in sorted(queues):
            if queues[prefix]:
                order.append(queues[prefix].pop(0))
    return order


SETUP_POOL = """if cfg.get('task_source', 'competition') == 'heldout':
    # LoRA training pool (2026-10-16): small files from this dataset, snapshots one file at a time, all hash-checked.
    code_root = K / 'datasets' / BENCH_DATASET
    sys.path.insert(0, str(code_root))
    import bench_heldout, pool_fetch
    pool_dir = Path(cfg['heldout_dir'])
    if not (pool_dir / 'tasks.jsonl').is_file():
        pool_fetch.assemble(code_root, pool_dir)
    data = bench_heldout.data_directory(cfg, K)
    assert data == pool_dir, (data, pool_dir)
    required = [data / 'workspace_sitecustomize.py', data / 'task-metadata.json']
    routes = bench_heldout.optional_json(data / 'env' / 'task-environments.json')
    required += [data / 'env' / bench_heldout.task_environment(i, routes) / 'requirements.lock' for i in cfg['tasks']]
    required += [data / 'snapshots' / (iid + '.tgz') for iid in cfg['tasks']]
    assert all(path.is_file() for path in required), 'Incomplete pool tree; stop before model download'
"""


BOOT_HEADER = '# Run once on an A100 runtime after the pool CPU control passes. Generation only; no promotion.'
# Split option (2026-10-16). Defaults leave launch.py's bytes untouched; the edits below are asserted and applied
# only after the pinned hash check, and only to the in-memory copy.
BOOT_SETTINGS = """
# Split option: BUNDLES=None runs both staged bundles, as before. ['v5l-b'] runs only attempt B while the Kaggle
# 4xL4 kernel (eval/lora-rft-20261016/kaggle-kernel) runs ['v5l-a']. GROUP_PARALLEL=None keeps the staged 3; with a
# single bundle, 6 keeps this A100 at the 6 streams that time_scale 1.6 was set for.
BUNDLES=None
GROUP_PARALLEL=None"""
BOOT_SPLIT = """if BUNDLES or GROUP_PARALLEL:
    staged=['v5l-a','v5l-b']
    chosen=list(BUNDLES or staged)
    assert chosen and set(chosen)<=set(staged) and len(set(chosen))==len(chosen),chosen
    over={'bundles':[b for b in staged if b in chosen]}
    if GROUP_PARALLEL:over['group_parallel']=int(GROUP_PARALLEL)
    text=source.decode()
    for old,new in ((\"LABEL='lora-rft-generation-v5l-x2-20261016'\",\"LABEL='lora-rft-generation-\"+'-'.join(over['bundles'])+\"-colab-20261016'\"),
                    (\"config=queue['configs'][phase]\",\"config={**queue['configs'][phase],**\"+repr(over)+\"}\")):
        assert text.count(old)==1,old
        text=text.replace(old,new)
    source=text.encode()
    print('Split launch:',over,flush=True)
"""
BOOT_EXEC = "exec(compile(source,'/content/launch.py','exec'))"


def stage(out, exclude=()):
    out = Path(out)
    if out.exists():
        raise FileExistsError(f'{out} exists; stage into a fresh directory')
    out.mkdir(parents=True)
    pool = json.loads((POOL / 'pool-manifest.json').read_text())
    files = {}

    for relative in sorted(set(pool['files']) - set(pool['remote_snapshots'])) + ['pool-manifest.json']:
        files['pool__' + relative.replace('/', '-SLASH-')] = (POOL / relative).read_bytes()
    previous = {p.name: p.read_bytes() for p in (PREVIOUS / 'dataset').iterdir() if p.is_file()}
    for path in sorted(BUNDLE.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            relative = path.relative_to(BUNDLE).as_posix().replace('/', '-SLASH-')
            data = path.read_bytes()
            assert previous['v5l-bflimits__' + relative] == data, 'v5l bundle differs from the full54 bytes: ' + relative
            files['v5l-a__' + relative] = files['v5l-b__' + relative] = data
    for name in ('bench_main_gemma.py', 'bench_heldout.py', 'bench_entry_gemma.py', 'kaggle_image_overrides.txt'):
        files[name] = (ROOT / 'dev/kaggle-bench/dataset' / name).read_bytes()
    for name in ('setup_install.py', 'run_bench.py'):
        files[name] = previous[name]
    for name in ('pool_fetch.py', 'control_launch.py'):
        files[name] = (HERE / name).read_bytes()

    setup = previous['setup_download.py'].decode()
    start = setup.index("if cfg.get('task_source', 'competition') == 'heldout':")
    end = setup.index("elif not (K / 'competitions/gemma-4-developer-agent/tasks.jsonl').exists():")
    files['setup_download.py'] = (setup[:start] + SETUP_POOL + setup[end:]).encode()
    launch = previous['launch.py'].decode()
    launch = replace_once(launch, '"""One owner-directed GPU queue: restored baseline, then structural sanity screen.',
                          '"""LoRA RFT generation: v5l-a and v5l-b (byte-identical v5l-bflimits) on the 202-task training pool.')
    launch = replace_once(launch, "LABEL='full54-v5l-bflimits-vs-ext-budgetfit-v5'", f"LABEL='{LABEL}'")
    launch = replace_once(launch, "BENCH_DATASET='raydestar/gemma-day-20261014'", f"BENCH_DATASET='{SLUG}'")
    launch = replace_once(launch, "HELDOUT_DATASET='raydestar/gemma-heldout'", f"HELDOUT_DATASET='{SLUG}'")
    launch = replace_once(launch, "print('Initial queue ended; releasing GPU. Full54 awaits reviewed sanity results.',flush=True)",
                          "print('Generation queue ended; releasing GPU. Selection happens offline.',flush=True)")
    files['launch.py'] = launch.encode()

    tasks = [t for t in pool['task_ids'] if t not in set(exclude)]
    common = {'mode': 'bench', 'task_source': 'heldout', 'bench_dataset': SLUG, 'heldout_dir': POOL_DIR,
              'heldout_work': '/content/heldout-runtime', 'tasks': interleave(tasks)}
    controls = {**common, 'patch_validation': True, 'bundles': ['gold', 'empty'], 'group_parallel': 2,
                'max_bench_minutes': 360, 'sandbox_root': '/content/heldout-sandboxes', 'patch_network_isolation': True,
                'note': 'LoRA pool CPU control: gold must resolve and empty must not. No model.'}
    generation = {**common, 'bundles': ['v5l-a', 'v5l-b'], 'concurrency': 2, 'task_parallel': 3, 'group_parallel': 3,
                  'time_scale': 1.6, 'model_handle': MODEL, 'max_bench_minutes': 460,
                  'note': 'LoRA RFT generation, 2 attempts/task via byte-identical v5l copies. Volume run, not parity; '
                          'no promotion. Per-task metadata envs make one group per task, so group_parallel=3 gives '
                          'the intended 3 tasks x 2 arms = 6 streams.'}
    queue = {'phases': ['generation'], 'execution_cap_minutes': 520, 'hard_cap_minutes': 530, 'max_rate_cu_h': 6.8,
             'purpose': 'LoRA RFT generation on the 202-task training pool; held-out tasks excluded by construction.',
             'configs': {'generation': generation}, 'excluded_after_controls': sorted(exclude)}
    files['controls_config.json'] = json.dumps(controls, indent=2).encode()
    files['bench_config.json'] = json.dumps(generation, indent=2).encode()
    files['queue.json'] = json.dumps(queue, indent=2).encode()
    for name, data in files.items():
        (out / name).write_bytes(data)
    for name in ('launch.py', 'setup_download.py', 'control_launch.py', 'pool_fetch.py', 'bench_heldout.py'):
        compile(files[name].decode(), name, 'exec')
    members = {name: sha(data) for name, data in sorted(files.items())}
    (out / 'members.json').write_text(json.dumps(members, indent=2))
    (out / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma LoRA RFT 20261016', 'id': SLUG,
                                                           'isPrivate': True, 'licenses': [{'name': 'other'}]}, indent=2))
    boot = (PREVIOUS / 'boot.py').read_text()
    boot = replace_once(boot, "# Run once after the 25-task CPU gate passes and A100 resource rate is checked.",
                        BOOT_HEADER + BOOT_SETTINGS)
    boot = boot.replace('raydestar/gemma-day-20261014', SLUG)
    boot = replace_once(boot, sha(previous['launch.py']), members['launch.py'])
    boot = replace_once(boot, BOOT_EXEC, BOOT_SPLIT + BOOT_EXEC)
    (HERE / 'boot_generation.py').write_text(boot)
    (HERE / 'boot_controls.py').write_text(
        '# Run once on a CPU Colab runtime (KAGGLE_API_TOKEN secret with notebook access). No model, no GPU.\n'
        'import hashlib,os,subprocess,sys\nfrom pathlib import Path\nfrom google.colab import userdata\n'
        "os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')\n"
        "subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)\n"
        f"subprocess.run(['kaggle','datasets','download','{SLUG}','-f','control_launch.py','-p','/content','-q'],check=True)\n"
        "source=Path('/content/control_launch.py').read_bytes()\n"
        f"assert hashlib.sha256(source).hexdigest()=='{members['control_launch.py']}','Control launch changed'\n"
        "exec(compile(source,'/content/control_launch.py','exec'))\n")
    return {'files': len(members) + 2, 'bytes': sum(map(len, files.values())), 'tasks': len(tasks),
            'launch_sha256': members['launch.py'], 'control_launch_sha256': members['control_launch.py']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'dataset')
    parser.add_argument('--exclude-failed', type=Path, help='controls verdict.json; drops its failed_tasks')
    args = parser.parse_args()
    exclude = json.loads(args.exclude_failed.read_text())['verdict']['failed_tasks'] if args.exclude_failed else ()
    print(json.dumps(stage(args.out, exclude)))
    print('Staged, not sent.')
