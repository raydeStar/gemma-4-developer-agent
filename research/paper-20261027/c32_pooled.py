"""c32's pooled net against v2 across every paired run, for the paper's section 6 (4 Nov, Claude). Metadata only.

The null model is c1_power.py's, frozen at its 27 Oct inputs: both arms at v2's per-task rates from c1_power.json,
each run convolved over its own task set. Runs: the four in c1_power.json (r1, r2 Vertex full54; r3 L4 full54; r4 L4
swing16) plus each F2 run (owner F2, c32 vs v2 full54 on Kaggle 4xL4) whose output folder exists:
eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2/out-v<N>/<label>/working/full54. F2 runs added this way leave
c1_power.json and the section 3 numbers unchanged.

  python -I research/paper-20261027/c32_pooled.py   -> c32_pooled.json
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import c1_power as C  # noqa: E402
import runs as R  # noqa: E402

F2 = R.ROOT / 'eval/dev-loop/20261030-friday/confirm-full54-c32-vs-v2'
CAND = 'v2-c32'


def paired(run):
    rows = {(e['bundle'], e['task']): e for e in run['rows'] if not e.get('infra')}
    tasks = sorted(k for (b, k) in rows if b == CAND and (R.V2, k) in rows)
    return tasks, sum(R.solved(rows[(CAND, k)]) - R.solved(rows[(R.V2, k)]) for k in tasks)


def main():
    c1 = json.loads((HERE / 'c1_power.json').read_text())
    p = {k: v['p'] for k, v in c1['per_task'].items()}
    all_runs = R.runs()
    named = [(r['run'], all_runs[r['run']]) for r in c1['variants_vs_v2'][CAND]['runs']]
    for out_dir in sorted(F2.glob('out-v*')):
        for root in sorted(out_dir.glob('*/working/full54')):
            run = R._load_new(root.relative_to(R.ROOT).as_posix(), 'Kaggle 4xL4 conc2')
            run['rows'] = [e for e in run['rows'] if e['task'] not in R.EXCLUDED]
            named.append((f'F2 {out_dir.name}', run))
    per_run, net, null = [], 0, {0: 1.0}
    for name, run in named:
        tasks, n = paired(run)
        tasks = [k for k in tasks if k in p]
        per_run.append({'run': name, 'tasks': len(tasks), 'net': n})
        net += n
        null = C.conv(null, C.net_dist(p, p, tasks, 1))
    out = {'candidate': CAND, 'runs': per_run, 'pooled_net': net, 'null_sd': round(C.sd(null), 2),
           'p_null_net_ge_obs': round(C.tail(null, net), 3),
           'p_null_net_le_obs': round(sum(x for k, x in null.items() if k <= net), 3)}
    (HERE / 'c32_pooled.json').write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
