"""Summarize tool events without emitting task text, patches or model thoughts."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    arms = {}
    for bundle in plan['config']['bundles']:
        used, repeated, after_edit, traces = Counter(), Counter(), Counter(), []
        for task in plan['config']['tasks']:
            paths = list(args.evidence.glob(f'groups/*/results/{bundle}/traces/trace_{task}.json'))
            assert len(paths) == 1, (bundle, task, 'Expected one complete trace')
            path = paths[0]
            trace = json.loads(path.read_text())
            seen, edit_epoch = {}, 0
            for step in trace.get('steps', []):
                for call in step.get('tool_calls') or []:
                    name = str(call.get('function_name') or '<missing>')
                    key = (name, json.dumps(call.get('arguments'), sort_keys=True, separators=(',', ':')))
                    used[name] += 1
                    if key in seen:
                        repeated[name] += 1
                        if edit_epoch > seen[key]:
                            after_edit[name] += 1
                    if name in ('edit_file', 'write_file'):
                        edit_epoch += 1
                    seen[key] = edit_epoch
            traces.append({'task': task, 'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        arms[bundle] = {'calls_by_tool': dict(used), 'repeats_by_tool': dict(repeated),
                        'repeats_with_intervening_edit_or_write_attempt': dict(after_edit), 'traces': traces}
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'arms': arms,
              'limits': ['Counts describe tool-call events, not proven usefulness or causal benefit.',
                         'Intervening edit/write attempts may fail; run_command mutations are not classified.',
                         'A repeated verification call after an edit can be valid; the prompt rule bans it nonetheless.'],
              'task_text_emitted': False, 'model_calls': 0}
    with args.output.open('x') as out:
        json.dump(report, out, indent=2)
    print(json.dumps({name: {key: value for key, value in arm.items() if key != 'traces'} for name, arm in arms.items()}))


if __name__ == '__main__':
    main()
