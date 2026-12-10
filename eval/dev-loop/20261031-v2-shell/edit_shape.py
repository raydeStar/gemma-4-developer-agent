"""Report only: the shape and outcome of each arm's source-writing calls in one screen pair.

Written 31 Oct after T1 pair 1, because readout_friday.py's mechanism counter files `python -c` writes under
python_inline and so missed most of v2-shell's edits (it reported 8 attempts, 0 failures). Counts edit_file /
write_file calls and run_command calls whose command writes a file, by shape, with the harness exit code or error
type. Uses only the trace parser in research/r21-reset-20261026/extract_runs.py. No rule reads this.

  python -I eval/dev-loop/20261031-v2-shell/edit_shape.py <run root>
"""
import json
from collections import Counter
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'research/r21-reset-20261026'))
import extract_runs as ex  # noqa: E402

WRITE = re.compile(r'write_text|\.write\(|open\([^)]*[\'"][wa]|sed\s+-i|>\s*\S+\.py\b|git\s+apply|\bpatch\b')


def shape(cmd):
    if re.search(r'\bpython3?\s+-c\b', cmd):
        return 'python -c'
    if re.search(r'\bpython3?\s+-?\s*<<', cmd):
        return 'python heredoc'
    if re.search(r'\bsed\s+-i\b', cmd):
        return 'sed -i'
    if re.search(r'\bcat\b.*<<|>\s*\S+\.py', cmd):
        return 'cat heredoc / redirect'
    return 'other'


def main():
    root = sys.argv[1]
    _, raw, _ = ex.load_rows(root)
    out = {}
    for arm in sorted({b for b, _ in raw}):
        c, asserts, tasks = Counter(), 0, set()
        for (b, t), (r, gdir) in raw.items():
            if b != arm:
                continue
            path = ex.find_trace(root, gdir, r)
            if path is None:
                continue
            for s in json.loads(Path(path).read_text(encoding='utf-8')).get('steps', []):
                tcs = s.get('tool_calls') or []
                fn = tcs[0].get('function_name') if tcs else None
                ob = s.get('observation')
                st, ety, _ = ex.obs_meta(ob)
                if fn in ('edit_file', 'write_file'):
                    key = f'{fn}: ' + ('ok' if st not in ('error', 'adk_error') else f'error {ety}')
                elif fn == 'run_command':
                    cmd = (tcs[0].get('arguments') or {}).get('command') or ''
                    if not WRITE.search(cmd):
                        continue
                    ec, _ = ex.obs_cmd_meta(ob)
                    key = f'{shape(cmd)}: ' + ('ok' if ec == 0 else f'exit {ec}' if ec is not None else f'error {ety}')
                    asserts += bool(re.search(r'assert\s+\S*count\(', cmd))
                else:
                    continue
                c[key] += 1
                tasks.add(t)
        out[arm] = {'writes': sum(c.values()), 'by_shape_and_outcome': dict(sorted(c.items())),
                    'run_command_writes_asserting_a_count': asserts, 'tasks_with_a_write': len(tasks)}
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
