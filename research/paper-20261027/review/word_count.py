"""Word count of the PAPER_DRAFT.md body at commit f992be9a (4 Nov 2026, Claude reviewer). Reads git, writes nothing.

Body = from the '# Small effects under a hard wall' title line to the line before the closing '---' rule
(the end of section 9). Two counts, each in two tokenisations:
  prose only        = headings, paragraphs and bullets; excludes table rows ('|' lines), figure captions
                      ('*Figure' lines) and image links ('![...]' lines)
  prose + tables + captions = everything in the body except image links
Markers (the bracketed UPDATE/VERIFY notes) are removed before counting, as the draft's own count does.
Tokenisations: 'whitespace' = every whitespace-separated token; 'words' = tokens containing a letter or digit
(drops bare '-', '|', '---', '×', '≈', '→' and the like).

  python -I research/paper-20261027/review/word_count.py
"""
import re
import subprocess

TEXT = subprocess.run(['git', 'show', 'f992be9a:research/paper-20261027/PAPER_DRAFT.md'], capture_output=True,
                      check=True).stdout.decode('utf-8')
MARK = re.compile('⟦[^⟧]*⟧')


def body_lines():
    lines = TEXT.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith('# Small effects under a hard wall'))
    end = next(i for i in range(start, len(lines)) if lines[i].strip() == '---')
    return lines[start:end]


def count(lines):
    toks = [t for l in lines for t in MARK.sub(' ', l).split()]
    return len(toks), sum(1 for t in toks if re.search(r'[A-Za-z0-9]', t))


def main():
    body = [l for l in body_lines() if not l.lstrip().startswith('![')]
    tables = [l for l in body if l.lstrip().startswith('|')]
    captions = [l for l in body if l.lstrip().startswith('*Figure')]
    prose = [l for l in body if l not in tables and l not in captions]
    markers = sum(len(MARK.findall(l)) for l in body)
    print('body lines', len(body), 'markers removed', markers)
    for name, ls in (('prose only', prose), ('tables', tables), ('captions', captions),
                     ('prose + tables + captions', body)):
        ws, words = count(ls)
        print(f'{name:28s} whitespace tokens {ws:5d}   words (alphanumeric tokens) {words:5d}')
    marker_tokens = sum(len(m.split()) for l in body for m in MARK.findall(l))
    print('tokens inside markers (not counted above):', marker_tokens)


if __name__ == '__main__':
    main()
