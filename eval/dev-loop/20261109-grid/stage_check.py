"""CPU check of the four staged grid runs (11 Nov 2026, Claude Fable 5.2). Reads local files only.

For each run<N>/ made by stage_runs.py:
  bundles   the two cells' five files in the dataset are byte-identical to the packaged archive that grid.json names
  panel     the 23 tasks, in order, of the finished v2-reads60 screen; no excluded or flagged task
  config    2 arms concurrent, task_parallel 1, held-out source, the model handle; cap 185 / 190; bench_config == queue config
  members   members.json hashes every dataset file except itself and dataset-metadata.json
  common    every other dataset file equals the reviewed screen's, launch.py differing only in its label and evidence slug
  kernel    the reviewed screen kernel but for its first line; metadata equal but for id, title and code file
  labels    all four labels and evidence datasets are distinct and used by no other staged run

  python -I eval/dev-loop/20261109-grid/stage_check.py   (from the workspace root) -> stage-check.json
"""
import hashlib
import json
from pathlib import Path
import re
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
GRID = json.loads((ROOT / 'research/plan-20261109/grid.json').read_text())
RUNS = {1: ('v2r-t2048-c32', 'v2r-t0-c60'), 2: ('v2r-t512-c44', 'v2r-t2048-c44'),
        3: ('v2r-t1024-c44', 'v2r-t0-c44'), 4: ('v2r-t512-c60', 'v2r-t1024-c60')}
POLICY = json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())
SCREEN = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())
LABEL_RE = re.compile(r"^LABEL='([^']*)'", re.M)
SLUG_RE = re.compile(r"^EVIDENCE_DATASET='([^']*)'", re.M)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def differing_lines(a, b):
    la, lb = a.split(b'\n'), b.split(b'\n')
    return None if len(la) != len(lb) else [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]


def main():
    checks, labels, slugs = {}, [], []
    ref_q = json.loads((REF / 'dataset/queue.json').read_text())
    ref_tasks = ref_q['configs']['full54']['tasks']
    ref_launch = (REF / 'dataset/launch.py').read_bytes()
    ref_kernel = (REF / 'kernel/gemma_info23_v2_reads60_l4.py').read_bytes()
    ref_meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    for n, cells in RUNS.items():
        d, k = HERE / f'run{n}/dataset', HERE / f'run{n}/kernel'
        ok = True
        for cell in cells:
            with zipfile.ZipFile(ROOT / GRID[cell]['package'] / 'submission.zip') as z:
                packed = {name: z.read(name) for name in z.namelist()}
            ok &= sha((ROOT / GRID[cell]['package'] / 'submission.zip').read_bytes()) == GRID[cell]['archive_sha256']
            staged = {p.name[len(cell) + 2:].replace('-SLASH-', '/'): p.read_bytes() for p in d.glob(cell + '__*')}
            ok &= staged == packed and len(staged) == 5
        checks[f'run{n}: both cells are byte-identical to their packaged archives'] = bool(ok)

        q = json.loads((d / 'queue.json').read_text())
        c = q['configs']['full54']
        tasks = c['tasks']
        checks[f'run{n}: the 23 tasks of the finished v2-reads60 screen, in order; none excluded or flagged'] = (
            tasks == ref_tasks == q['full54_tasks'] and len(tasks) == 23
            and not set(tasks) & (set(POLICY['excluded_task_ids']) | set(SCREEN['flagged'])))
        ref_c = ref_q['configs']['full54']
        same = all(c[key] == ref_c[key] for key in ('mode', 'task_source', 'bench_dataset', 'heldout_work', 'concurrency',
                                                     'task_parallel', 'model_handle', 'time_scale', 'time_scale_by_gpu',
                                                     'max_bench_minutes'))
        checks[f'run{n}: two concurrent arms = the two cells; other config as the reviewed screen; cap 185/190'] = (
            same and c['bundles'] == list(cells) and c['concurrency'] == 2 and c['task_parallel'] == 1
            and q['execution_cap_minutes'] == 185 and q['hard_cap_minutes'] == 190 and q['phases'] == ['full54']
            and json.loads((d / 'bench_config.json').read_text()) == c)

        members = json.loads((d / 'members.json').read_text())
        files = {p.name: sha(p.read_bytes()) for p in d.iterdir() if p.name not in ('members.json', 'dataset-metadata.json')}
        checks[f'run{n}: members.json hashes every dataset file'] = members == files and len(files) == 20

        common = [p.name for p in (REF / 'dataset').iterdir() if '__' not in p.name
                  and p.name not in ('members.json', 'queue.json', 'bench_config.json', 'launch.py')]
        launch = (d / 'launch.py').read_bytes()
        diff = differing_lines(ref_launch, launch)
        changed = [launch.split(b'\n')[i].decode() for i in diff or []]
        label, slug = LABEL_RE.findall(launch.decode()), SLUG_RE.findall(launch.decode())
        checks[f'run{n}: other dataset files equal the reviewed screen; launch.py differs only in label and evidence slug'] = (
            all((d / f).read_bytes() == (REF / 'dataset' / f).read_bytes() for f in common) and len(common) == 8
            and diff is not None and len(changed) == 2 and changed[0].startswith('LABEL=') and changed[1].startswith('EVIDENCE_DATASET=')
            and len(label) == 1 and len(slug) == 1 and label[0].startswith(f'grid-run{n}-' + '-and-'.join(cells)))
        labels += label
        slugs += slug

        code = k / f'gemma_grid_run{n}_l4.py'
        kd = differing_lines(ref_kernel, code.read_bytes())
        meta = json.loads((k / 'kernel-metadata.json').read_text())
        checks[f'run{n}: kernel is the reviewed screen kernel but for line 1; metadata but for id, title, code file'] = (
            kd == [0] and all(cell.encode() in code.read_bytes().split(b'\n')[0] for cell in cells)
            and {x: y for x, y in meta.items() if x not in ('id', 'title', 'code_file')}
            == {x: y for x, y in ref_meta.items() if x not in ('id', 'title', 'code_file')}
            and meta['id'] == f'raydestar/gemma-grid-run{n}-l4' and meta['title'] == f'gemma-grid-run{n}-l4'
            and meta['code_file'] == code.name and meta['enable_internet'] is False and meta['machine_shape'] == 'NvidiaL4')

    others = set()
    for path in (ROOT / 'eval/dev-loop').glob('**/dataset/launch.py'):
        if HERE not in path.parents:
            text = path.read_text(encoding='utf-8', errors='replace')
            others.update(LABEL_RE.findall(text) + SLUG_RE.findall(text))
    checks['labels and evidence datasets: four distinct of each, none used by another staged run'] = (
        len(set(labels)) == 4 and len(set(slugs)) == 4 and not (set(labels) | set(slugs)) & others)
    cells = [c for pair in RUNS.values() for c in pair]
    checks['eight distinct cells, all in grid.json, none of the thoughts-not-carried row'] = (
        len(set(cells)) == 8 and all(c in GRID and GRID[c]['carry_thoughts'] for c in cells))
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}")
    (HERE / 'stage-check.json').write_text(json.dumps(checks, indent=1))


if __name__ == '__main__':
    main()
