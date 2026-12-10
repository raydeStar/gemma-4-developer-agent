"""Build M1's filler prompts from our own v2 agent traces (CPU only).

Each prompt is one task's prompt followed by that run's own tool observations, so token mix and length match what
v2 actually sends. No hidden tests, gold patches or holdout content are read: only `steps` of our agent traces.
Output: prompts.json = {"system": v2 system.md, "texts": [3 long texts from 3 repos]}.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TRACES = ROOT / 'eval/dev-loop/20261020/full54-cproof-r1-vertex/evidence/final/evidence/working/full54/groups'
PICKS = ['marshmallow/results/ext-budgetaware-v2/traces/trace_marshmallow_1524.json',
         'pvlib/results/ext-budgetaware-v2/traces/trace_pvlib_1154.json',
         'pydicom/results/ext-budgetaware-v2/traces/trace_pydicom_1050.json']
TARGET_CHARS = 52_000


def observation_text(step):
    raw = (step.get('observation') or {}).get('content') or ''
    try:
        body = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    return body.get('content') or body.get('stdout') or json.dumps(body)[:5000]


def build(trace_path):
    steps = json.loads(trace_path.read_text(encoding='utf-8'))['steps']
    parts = [next(s['message'] for s in steps if s['source'] == 'user')]
    for step in steps:
        if step['source'] == 'agent':
            parts.append('\n\n# Tool result\n' + observation_text(step))
    text = ''.join(parts)
    while len(text) < TARGET_CHARS:  # short runs: repeat observations rather than pad with junk
        text += ''.join(parts[1:]) or parts[0]
    return text[:TARGET_CHARS]


def main():
    system = (ROOT / 'submissions/ext-budgetaware-v2/prompts/system.md').read_text(encoding='utf-8')
    texts = []
    for rel in PICKS:
        path = TRACES / rel
        if not path.exists():
            hits = sorted(TRACES.glob('*/results/ext-budgetaware-v2/traces/' + Path(rel).name))
            path = hits[0]
        texts.append(build(path))
    out = Path(__file__).with_name('prompts.json')
    out.write_text(json.dumps({'system': system, 'texts': texts, 'sources': PICKS}), encoding='utf-8')
    print(out, [len(t) for t in texts])


if __name__ == '__main__':
    main()
