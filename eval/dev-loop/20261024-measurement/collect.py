"""Per-task outcomes for every scorer-pressure full54 v2 run and the two c32 runs (resolved, duration, calls).
Metadata only: resolved flags, durations, tool-call counts, own patch file names. Writes outcomes.json."""
import glob, json, re
from pathlib import Path
BS = chr(92)
DEV = Path(__file__).resolve().parents[1]
RUNS = ['20261017/full54-v2fast6-vs-v2-hostedcap', '20261019/full54-v2act-vs-v2-r1', '20261019/full54-v2act-vs-v2-r2-vertex',
        '20261020/full54-cproof-r1-vertex', '20261020/full54-locator-probe-r1b-vertex', '20261020/full54-temp-r1-vertex',
        '20261024-c32/evidence-r1', '20261024-c32/evidence-r2']
out = {}
for run in RUNS:
    for f in glob.glob(str(DEV / run / '**' / 'summary.json'), recursive=True):
        g = f.replace(BS, '/')
        if '/download/' in g or '/agents/' in g:
            continue
        d = json.load(open(f, encoding='utf-8'))
        for r in d.get('runs', []):
            m = re.search(r'/results/([^/]+)/traces/trace_(.+)\.json', (r.get('trace_path') or '').replace(BS, '/'))
            if not m or m.group(1) not in ('ext-budgetaware-v2', 'v2-c32'):
                continue
            key = f'{run}|{m.group(1)}'
            out.setdefault(key, {})[m.group(2)] = {
                'resolved': bool(r.get('resolved')), 'seconds': r.get('duration_seconds'),
                'calls': r.get('tool_calls'), 'patch_files': re.findall(r'^diff --git a/(\S+)', r.get('patch') or '', re.M),
                'trace': (r.get('trace_path') or '').replace(BS, '/').split('/working/')[-1]}
for k, v in out.items():
    print(k, len(v), sum(x['resolved'] for x in v.values()))
Path('outcomes.json').write_text(json.dumps(out, indent=1))
