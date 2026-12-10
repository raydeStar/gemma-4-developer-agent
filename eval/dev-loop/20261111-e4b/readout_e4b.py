"""Readout for the E4B baseline run (11 Nov 2026, Claude Fable 5.2). CPU only, metadata only. Descriptive: no label.

Per arm, on the 23-task panel: complete or not, solves, episodes with no source edit, summed duration, time-cap hits,
episodes with a refused call, model turns, seconds per model turn, completion tokens per turn, and which tasks it solved.
The six 31B anchor-class arms on the same panel are printed beside it for scale (eval/dev-loop/20261109-grid).

  python -I eval/dev-loop/20261111-e4b/readout_e4b.py <run root>   -> readout-e4b.json
      run root = eval/dev-loop/20261111-e4b/run/out-v1/<kaggle-l4-...>/working/full54 (relative to the workspace root)
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261109-grid'))
import readout_grid as G  # noqa: E402

PANEL = json.loads((HERE / 'run/dataset/queue.json').read_text())['full54_tasks']


def arms(root):
    stats, scale = G.load(root, PANEL)
    run = G.R._load_new(root, 'Kaggle 4xL4 conc2')
    for bundle, s in stats.items():
        rows = [e for e in run['rows'] if e['bundle'] == bundle and e['task'] in PANEL and e.get('steps')]
        s['solved_tasks'] = sorted(e['task'] for e in rows if G.R.solved(e))
        s['seconds_per_model_turn'] = round(s['duration_min'] * 60 / s['model_turns'], 1) if s['model_turns'] else None
        s['time_scale'] = scale
    return stats


def main(argv):
    ref = G.reference(PANEL)
    out = {'reference_31b': ref, 'e4b': arms(argv[0])}
    G.show(ref['arms'], '31B reference arms (23 tasks)')
    G.show([{'bundle': b, **s} for b, s in out['e4b'].items()], 'E4B arms')
    for b, s in out['e4b'].items():
        print(b, 'model turns', s['model_turns'], '| seconds per turn', s['seconds_per_model_turn'], '| solved:', ', '.join(s['solved_tasks']) or 'none')
    (HERE / 'readout-e4b.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
