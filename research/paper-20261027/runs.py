"""Shared episode loader for the paper measurements (27 Oct, Claude). Metadata only.

Returns the 16 runs in research/r21-reset-20261026/runs_extract.json plus the two Kaggle 4xL4 swing20 runs made after
it (26 Oct c32-7m screen, 27 Oct option A), parsed with the same extractor functions. Rows whose task is in the
promotion policy's excluded_task_ids are dropped. No patch text, thoughts, prompts or tool output are read.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import extract_runs as ex  # noqa: E402

EXCLUDED = set(json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())['excluded_task_ids'])
NEW_RUNS = {
    'c32_7m_screen': ('eval/dev-loop/20261026-c32-7m/kaggle-l4/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-c32-7m/'
                      'working/full54', 'Kaggle 4xL4 conc2'),
    'optA': ('eval/dev-loop/20261030-friday/optA-swing20-v2k1024-vs-v2/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-k1024/'
             'working/full54', 'Kaggle 4xL4 conc2'),
}
V2 = 'ext-budgetaware-v2'


def _load_new(root, hw):
    cfg, rows, sources = ex.load_rows(root)
    recs = []
    for (bundle, task), (r, gdir) in sorted(rows.items()):
        if 'exception' in r or r.get('skipped'):
            recs.append({'bundle': bundle, 'task': task, 'infra': True})
            continue
        rec = {'bundle': bundle, 'task': task, 'resolved': bool(r.get('resolved')), 'status': r.get('status'),
               'err': ex.err_cat(r.get('error_message')), 'dur': r.get('duration_seconds'),
               'tool_calls': r.get('tool_calls'), 'llm_calls': r.get('total_llm_calls'), 'exit': r.get('test_exit_code')}
        tp = ex.find_trace(root, gdir, r)
        if tp is not None:
            rec['t0'], rec['steps'] = ex.parse_trace(tp)
        recs.append(rec)
    return {'root': root, 'hw': hw, 'time_scale': float(cfg.get('time_scale') or 1.0),
            'bundles': sorted({k[0] for k in rows}), 'sources': sources, 'rows': recs}


def runs():
    out = json.loads((ROOT / 'research/r21-reset-20261026/runs_extract.json').read_text())['runs']
    for name, (root, hw) in NEW_RUNS.items():
        out[name] = _load_new(root, hw)
    for r in out.values():
        r['rows'] = [e for e in r['rows'] if e['task'] not in EXCLUDED]
    return out


def solved(e):
    return str(e.get('resolved')) == 'True'
