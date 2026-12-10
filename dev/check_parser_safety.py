"""Refuse bundles whose prompt or skill text shows list-shaped tool arguments.

vLLM 0.19.1's gemma4 tool parser can loop forever in _parse_gemma4_array (Colab sanity12, 2026-10-14:
stall dump in eval/dev-loop/20261014-morning/sanity12-return-v20). Examples teach the model to emit
arrays, so no example may show one. Usage: python dev/check_parser_safety.py submissions/<bundle> ...
"""
import re
import sys
from pathlib import Path

PATTERNS = [
    re.compile(r'\bargs\b\W{0,4}[:=]\s*\['),      # args: [...], "args": [...], args=[...]
    re.compile(r'\[\s*["\']--'),                  # ["--flag", ...]
]
TEXT = {'.md', '.yaml', '.yml', '.txt'}


def findings(bundle):
    out = []
    for path in sorted(Path(bundle).rglob('*')):
        if path.suffix not in TEXT or '__pycache__' in path.parts:
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if any(p.search(line) for p in PATTERNS):
                out.append(f'{path}:{number}: {line.strip()[:120]}')
    return out


def main(argv):
    bad = [f for bundle in argv for f in findings(bundle)]
    print('\n'.join(bad) or 'parser-safe: no list-shaped tool-argument examples')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
