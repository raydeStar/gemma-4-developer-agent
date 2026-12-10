"""Word count of the PAPER_DRAFT.md body, draft 2 onward (6 Nov 2026, Claude). Reads the working file, writes nothing.

Counted body = from the '# Small effects under a hard wall' title line up to the '## References' heading. The
References are left out because the host said they do not count (paper forum 749546). Tables and figure captions
are counted, since whether they count is unanswered. Image-link lines and the bracketed UPDATE/VERIFY markers are
removed first, as in review/word_count.py (the draft-1 count, which this mirrors).

  python -I research/paper-20261027/review/word_count_draft2.py
"""
import re
from pathlib import Path

TEXT = (Path(__file__).resolve().parent.parent / 'PAPER_DRAFT.md').read_text(encoding='utf-8')
MARK = re.compile('⟦[^⟧]*⟧')


def count(lines):
    toks = [t for l in lines for t in MARK.sub(' ', l).split()]
    return len(toks), sum(1 for t in toks if re.search(r'[A-Za-z0-9]', t))


def main():
    lines = TEXT.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith('# Small effects under a hard wall'))
    end = next(i for i in range(start, len(lines)) if lines[i].startswith('## References'))
    body = [l for l in lines[start:end] if not l.lstrip().startswith('![')]
    tables = [l for l in body if l.lstrip().startswith('|')]
    captions = [l for l in body if l.lstrip().startswith('*Figure')]
    prose = [l for l in body if l not in tables and l not in captions]
    sections, cur = {}, 'title'
    for l in body:
        if l.startswith('## '):
            cur = l[3:].strip()
        sections.setdefault(cur, []).append(l)
    print('markers removed:', sum(len(MARK.findall(l)) for l in body))
    for name, ls in (('prose only', prose), ('tables', tables), ('captions', captions),
                     ('prose + tables + captions', body)):
        ws, words = count(ls)
        print(f'{name:28s} whitespace tokens {ws:5d}   words (alphanumeric tokens) {words:5d}')
    print('by section (whitespace tokens):')
    for name, ls in sections.items():
        print(f'  {count(ls)[0]:5d}  {name}')


if __name__ == '__main__':
    main()
