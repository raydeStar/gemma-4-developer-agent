"""CPU check: the pinned vLLM 0.19.1 Gemma 4 tool parser on v2-shell's edit shape (one heredoc Python script per edit).

Loads only the parser's constants and its pure argument functions (_parse_gemma4_value/_args/_array) from the wheel
in official/wheelhouse, plus the tool-call regex from Gemma4ToolParser.__init__, without importing vLLM. Feeds
complete model outputs whose run_command argument is a heredoc edit full of brackets, braces, quotes and newlines,
and checks each comes back byte-exact and quickly (the known freeze is in _parse_gemma4_array, not string values).
"""
import json
from pathlib import Path
import re
import time
import zipfile

ROOT = Path(__file__).resolve().parents[3]
WHEEL = ROOT / 'official/wheelhouse/vllm-0.19.1-cp38-abi3-manylinux_2_31_x86_64.whl'
D = '<|"|>'

EDITS = [
    '''python - <<'PY'
from pathlib import Path
path = Path("pkg/mod.py")
text = path.read_text()
old = \'\'\'    if x in [a, b]:
        return {"k": d[0]}
\'\'\'
new = \'\'\'    if x in (a, b, c):
        return {"k": d[0], "v": [1, 2]}
\'\'\'
assert text.count(old) == 1, text.count(old)
path.write_text(text.replace(old, new, 1))
print("edited")
PY''',
    '''python - <<'PY'
from pathlib import Path
path = Path("src/fmt.py")
text = path.read_text()
old = 'return f"{name}[{idx}]"\\n'
new = 'return f"{name}[{idx!r}]" if idx else "{}"\\n'
assert text.count(old) == 1, text.count(old)
path.write_text(text.replace(old, new, 1))
PY''',
]


def load():
    src = zipfile.ZipFile(WHEEL).read('vllm/tool_parsers/gemma4_tool_parser.py').decode().splitlines()
    first = next(i for i, l in enumerate(src) if l.startswith('TOOL_CALL_START'))
    last = next(i for i, l in enumerate(src) if l.startswith('class Gemma4ToolParser'))
    ns = {'re': re}
    exec('\n'.join(src[first:last]), ns)
    at = next(i for i, l in enumerate(src) if 'self.tool_call_regex = re.compile(' in l)
    pattern = re.search(r'r"(.*)"', src[at + 1])[1]
    return ns['_parse_gemma4_args'], re.compile(pattern, re.DOTALL)


def main():
    parse_args, call_regex = load()
    rows = []
    for cmd in EDITS:
        output = f'<|tool_call>call:run_command{{command:{D}{cmd}{D}}}<tool_call|>'
        t0 = time.perf_counter()
        calls = [(name, parse_args(args)) for name, args in call_regex.findall(output)]
        rows.append({'ok': calls == [('run_command', {'command': cmd})], 'seconds': round(time.perf_counter() - t0, 4)})
    checks = {'every heredoc edit parses byte-exact': all(r['ok'] for r in rows),
              'each parse under 0.1 s': all(r['seconds'] < 0.1 for r in rows)}
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name)
    (Path(__file__).with_name('parser-check.json')).write_text(json.dumps({'rows': rows, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
