"""Stage the v2 RFT generation launch dataset (2026-10-20). CPU only; uploads nothing.

    python eval/lora-rft-20261020-v2gen/stage_v2gen.py

Writes eval/lora-rft-20261020-v2gen/dataset/ (flat, private, slug raydestar/gemma-lora-rft-v2gen-20261020):
  pool__*, pool_fetch.py, bench code, setup_*.py, run_bench.py
                       byte-identical to the 10-16 generation dataset (eval/lora-rft-20261016/dataset-v2), checked
                       against its members.json; the 202 snapshots are still fetched one file at a time from
                       raydestar/gemma-lora-cpu-20261014 by pool_fetch.py
  v2-a__*, v2-b__*     two byte-identical copies of submissions/ext-budgetaware-v2 (Igor Zharov, Apache 2.0,
                       public 0.22), checked against the sha256 lines in its SOURCE.md
  queue.json, bench_config.json
                       the 10-16 phase "generation" (202 tasks interleaved by repo, concurrency 2, task_parallel 3,
                       group_parallel 3, time_scale 1.6, max_bench_minutes 460) with bundles v2-a/v2-b
  launch_a.py, launch_b.py
                       the 10-16 launch.py with: its label, this dataset, launch_evidence.py spliced in (per-run
                       private evidence dataset per attempt, 20-min snapshots, final evidence.zip with traces and
                       without adapter weights), the members.json per-file download fallback, and ONE bundle per
                       file: config={**phase config, 'bundles': ['v2-x'], 'group_parallel': 6} -> 6 tasks x 1 arm
                       = the same 6 streams on one A100-40GB as the 10-16 Colab split runs
  members.json, dataset-metadata.json
and boot_a.py / boot_b.py beside it (pinned launcher hashes; read by eval/vertex/submit_job.py --launch-file, and
usable as a Colab A100 cell). Each Vertex job runs one launcher: run_bench_vertex.py --launch-file launch_a.py.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'eval/dev-loop'))
import prepare_screen  # noqa: E402  (evidence splice + robust download, the same bytes every screen uses)
from screen_report import evidence_slug  # noqa: E402

SOURCE = ROOT / 'eval/lora-rft-20261016/dataset-v2'
BUNDLE = ROOT / 'submissions/ext-budgetaware-v2'
SLUG = 'raydestar/gemma-lora-rft-v2gen-20261020'
TITLE = 'Gemma LoRA RFT v2gen 20261020'
OLD_LABEL = "LABEL='lora-rft-generation-v5l-x2-20261016'"
OLD_DATASETS = ("BENCH_DATASET='raydestar/gemma-lora-rft-20261016'\n"
                "HELDOUT_DATASET='raydestar/gemma-lora-rft-20261016'\n")
OLD_DOC = ('"""LoRA RFT generation: v5l-a and v5l-b (byte-identical v5l-bflimits) on the 202-task training pool.\n')
CONFIG_LINE = "        config=queue['configs'][phase]\n"
ATTEMPTS = {'a': 'v2-a', 'b': 'v2-b'}
GROUP_PARALLEL_SINGLE = 6
COMMON = ('bench_entry_gemma.py', 'bench_heldout.py', 'bench_main_gemma.py', 'kaggle_image_overrides.txt',
          'pool_fetch.py', 'run_bench.py', 'setup_download.py', 'setup_install.py')


def label(x):
    return f'lora-rft-v2gen-{x}-vertex-20261020'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        raise SystemExit(f'{what}: anchor not found exactly once; refusing to patch')
    return text.replace(old, new)


def bundle_files():
    """{relative posix path: bytes} of the v2 bundle, verified against SOURCE.md's published sha256 lines."""
    files = {p.relative_to(BUNDLE).as_posix(): p.read_bytes() for p in sorted(BUNDLE.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts and p.name != 'SOURCE.md'}
    pinned = dict((name, digest) for digest, name in
                  re.findall(r'^([0-9a-f]{64})\s+(\S+)$', (BUNDLE / 'SOURCE.md').read_text(encoding='utf-8'), re.M))
    if set(files) != set(pinned) or any(sha(files[n]) != pinned[n] for n in files):
        raise SystemExit(f'{BUNDLE} differs from the bytes pinned in its SOURCE.md')
    return files


def launch_text(x, base):
    alias = ATTEMPTS[x]
    text = replace_once(base, OLD_DOC, f'"""LoRA RFT generation, attempt {x}: {alias} (byte-identical '
                        'ext-budgetaware-v2) on the 202-task training pool, one bundle per Vertex job.\n', 'docstring')
    attempt = {'bundles': [alias], 'group_parallel': GROUP_PARALLEL_SINGLE}
    text = replace_once(text, OLD_LABEL, f"LABEL='{label(x)}'\nATTEMPT={attempt!r}", 'label')
    text = replace_once(text, OLD_DATASETS, f"BENCH_DATASET='{SLUG}'\nHELDOUT_DATASET='{SLUG}'\n", 'datasets')
    text = prepare_screen.evidence_patch(text, evidence_slug(label(x), SLUG.split('/')[0]))
    text = replace_once(text, prepare_screen.BENCH_DOWNLOAD, prepare_screen.BENCH_DOWNLOAD_ROBUST, 'bench download')
    text = replace_once(text, CONFIG_LINE, "        config={**queue['configs'][phase],**ATTEMPT}\n", 'bundle select')
    compile(text, f'launch_{x}.py', 'exec')
    return text


def boot_text(x, digest):
    name = f'launch_{x}.py'
    return (f'# Attempt {x} of the v2 RFT generation ({label(x)}). Vertex runs this launcher via\n'
            f'# run_bench_vertex.py --launch-file {name}; this cell is the Colab A100 equivalent. Generation only.\n'
            'import hashlib,os,subprocess,sys\n'
            'from pathlib import Path\n'
            'from google.colab import userdata\n'
            "os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')\n"
            "subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)\n"
            f"subprocess.run(['kaggle','datasets','download','{SLUG}','-f','{name}','-p','/content','-q'],check=True)\n"
            f"source=Path('/content/{name}').read_bytes()\n"
            f"assert hashlib.sha256(source).hexdigest()=='{digest}','Launch changed; stop before spending GPU time.'\n"
            f"exec(compile(source,'/content/{name}','exec'))\n")


def stage(out=HERE):
    out = Path(out)
    data = out / 'dataset'
    if data.exists():
        shutil.rmtree(data)
    data.mkdir(parents=True)
    old_members = json.loads((SOURCE / 'members.json').read_text(encoding='utf-8'))
    names = [n for n in old_members if n.startswith('pool__')] + list(COMMON)
    for name in names:
        if sha((SOURCE / name).read_bytes()) != old_members[name]:
            raise SystemExit(f'{SOURCE / name} changed since the 10-16 generation dataset was published')
        shutil.copy2(SOURCE / name, data / name)
    for alias in ATTEMPTS.values():
        for rel, raw in bundle_files().items():
            (data / (alias + '__' + rel.replace('/', '-SLASH-'))).write_bytes(raw)

    queue = json.loads((SOURCE / 'queue.json').read_text(encoding='utf-8'))
    if queue['phases'] != ['generation'] or len(queue['configs']['generation']['tasks']) != 202:
        raise SystemExit('10-16 queue is not the 202-task generation phase')
    config = queue['configs']['generation']
    config.update(bench_dataset=SLUG, bundles=list(ATTEMPTS.values()), note=(
        'LoRA RFT generation with ext-budgetaware-v2 (Igor Zharov, Apache 2.0, public 0.22), 2 attempts/task via '
        'byte-identical copies v2-a/v2-b. Volume run, not parity; no promotion. Each Vertex job runs one copy '
        f'(launch_a.py / launch_b.py override bundles and group_parallel={GROUP_PARALLEL_SINGLE}: 6 tasks x 1 arm = '
        '6 streams). Both copies together (group_parallel 3 x 2 arms) is also 6 streams.'))
    queue['purpose'] = ('LoRA RFT generation (v2 bundle) on the 202-task training pool; held-out tasks excluded by '
                        'construction.')
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))

    raw = (SOURCE / 'launch.py').read_bytes()
    if sha(raw) != old_members['launch.py']:
        raise SystemExit('10-16 launch.py changed since publication')
    base = raw.decode('utf-8').replace('\r\n', '\n')  # published with CRLF; the patch anchors are LF
    for x in ATTEMPTS:
        (data / f'launch_{x}.py').write_text(launch_text(x, base), encoding='utf-8', newline='\n')
    for path in data.glob('*.py'):
        compile(path.read_text(encoding='utf-8'), str(path), 'exec')
    (data / 'dataset-metadata.json').write_text(json.dumps({'title': TITLE, 'id': SLUG, 'isPrivate': True,
                                                            'licenses': [{'name': 'other'}]}, indent=2))
    members = {p.name: sha(p.read_bytes()) for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))
    for x in ATTEMPTS:
        (out / f'boot_{x}.py').write_text(boot_text(x, members[f'launch_{x}.py']), encoding='utf-8', newline='\n')
    files = sorted(p.name for p in data.iterdir())
    info = {'dataset': SLUG, 'files': len(files), 'bytes': sum((data / f).stat().st_size for f in files),
            'tasks': len(config['tasks']),
            'attempts': {x: {'label': label(x), 'bundle': ATTEMPTS[x], 'launch_file': f'launch_{x}.py',
                             'launch_sha256': members[f'launch_{x}.py'],
                             'evidence_dataset': evidence_slug(label(x), SLUG.split('/')[0])} for x in ATTEMPTS}}
    (out / 'stage.json').write_text(json.dumps(info, indent=1) + '\n')
    return info


if __name__ == '__main__':
    info = stage()
    print(json.dumps(info, indent=1))
    print('\n# Publish (new private dataset; never --public):')
    print(f'kaggle datasets create -p "{HERE / "dataset"}" --dir-mode skip')
