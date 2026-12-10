"""Freeze two public-test selection routes before execution, without outcome labels."""
import ast
import collections
import hashlib
import json
from pathlib import Path
import re
import time
from prepare_audit import OUT, ROOT, PRIOR, load, save, sha

GENERIC = {'__init__', 'utils', 'util', 'models', 'main', 'core', 'base', 'common', 'types', 'helpers', 'compat', '_compat'}
STOP = set('this that with from have when then they there their which what into some only return returns import class self assert should would could error errors test tests true false none file files code python example please before after support current using issue does data name value values line lines object objects function functions'.split())


def terms(text):
    words = re.findall(r'[A-Za-z_][A-Za-z_0-9]*', text)
    return {w.lower() for word in words for w in re.split(r'_|(?<=[a-z])(?=[A-Z])', word)
            if len(w) >= 4 and w.lower() not in STOP}


def changes(text):
    files, names = set(), set()
    for line in text.splitlines():
        if line.startswith('+++ b/'):
            files.add(line[6:])
        if line.startswith('@@'):
            match = re.search(r'@@.*@@\s*(?:async\s+)?(?:def|class)\s+(\w+)', line)
        elif line[:1] in '+-' and not line.startswith(('+++', '---')):
            match = re.match(r'[+-]\s*(?:async\s+)?(?:def|class)\s+(\w+)', line)
        else:
            match = None
        if match and not match[1].startswith('__'):
            names.add(match[1])
    return sorted(files), sorted(names)


def old_selection(files, names, contents):
    # Preserve the archived verifier's name-match scoring and three-file cap.
    search = names + [Path(f).stem for f in files if Path(f).stem not in GENERIC]
    if not search:
        return []
    scores = {}
    for term in search:
        pattern = re.compile(r'(?<!\w)' + re.escape(term) + r'(?!\w)')
        for name, body in sorted(contents.items()):
            if pattern.search(body):
                scores[name] = scores.get(name, 0) + 1
    ranked = sorted(scores, key=lambda p: (-scores[p], len(p)))[:3]
    if len(ranked) < 3:
        parts = {c for f in files for c in str(Path(f).with_suffix('')).replace('\\', '/').split('/')[1:]} - GENERIC
        prefixes = [c.lower()[:max(4, len(c) - 3)] for c in parts if len(c) >= 4]
        fallback = sorted((p for p in contents if p not in ranked and any(x in p.lower() for x in prefixes)),
                          key=lambda p: (not any(x in Path(p).name.lower() for x in prefixes), len(p)))
        ranked += fallback[:3-len(ranked)]
    return ranked


def nodes(tree, body, path, parents=()):
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            yield from nodes(node, body, path, parents + (node.name,))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test'):
            segment = ast.get_source_segment(body, node) or ''
            yield {'node': '::'.join((path,) + parents + (node.name,)), 'path': path,
                   'line': node.lineno, 'body': segment, 'name': ' '.join(parents + (node.name,))}


def main():
    records = []
    for row in load(OUT / 'public-manifest.json')['records']:
        start = time.perf_counter()
        task = row['task']
        base = OUT / 'public' / task
        issue_path = PRIOR / 'intake' / task / 'issue.txt'
        issue = issue_path.read_text(encoding='utf-8')
        test_paths = [p for p in row['test_files'] if
                      any(part in ('tests', 'test', 'testing') for part in Path(p).parts[:-1])
                      or Path(p).name.startswith('test_') or Path(p).name.endswith('_test.py')]
        content = {p: (base / p).read_text(encoding='utf-8', errors='replace') for p in test_paths}
        by_version, all_changed, all_names = {}, set(), set()
        for version in ('a', 'b'):
            files, names = changes((PRIOR / 'intake' / task / f'production-{version}.diff').read_text(encoding='utf-8'))
            by_version[version] = {'files': files, 'names': names, 'selected_files': old_selection(files, names, content)}
            all_changed.update(files)
            all_names.update(names)
        # This alternative deliberately uses only issue text + public test text.
        # No paired patch, witness, reviewer output, or known defect enters its score.
        issue_terms = terms(issue)
        candidates, parse_errors = [], []
        for path, body in content.items():
            try:
                tree = ast.parse(body)
            except SyntaxError as exc:
                parse_errors.append({'path': path, 'error': str(exc)})
                continue
            for candidate in nodes(tree, body, path):
                body_matches = terms(candidate['body']) & issue_terms
                name_matches = terms(candidate['name']) & issue_terms
                score = len(body_matches) + 3 * len(name_matches)
                if not score:
                    continue
                candidate.update(score=score, body_matches=sorted(body_matches), name_matches=sorted(name_matches))
                del candidate['body']
                candidates.append(candidate)
        candidates.sort(key=lambda x: (-x['score'], x['node']))
        selected = candidates[:8]
        # Execute each distinct legacy selection once per source version; usually identical.
        legacy_suites = []
        for version, result in by_version.items():
            targets = result['selected_files']
            if targets and not any(s['targets'] == targets for s in legacy_suites):
                legacy_suites.append({'id': f'legacy_{version}', 'targets': targets})
        suites = legacy_suites + ([{'id': 'issue_nodes', 'targets': [n['node'] for n in selected]}] if selected else [])
        records.append({'task': task, 'python': row['python'], 'prefix': row['prefix'],
                        'issue_sha256': sha(issue_path), 'changed_files_union_for_observation_only': sorted(all_changed),
                        'legacy_by_version': by_version, 'suites': suites, 'selected_issue_nodes': selected,
                        'positive_scored_nodes': len(candidates), 'parse_errors': parse_errors,
                        'selection_seconds': time.perf_counter()-start})
        print(task, 'legacy:', [s['targets'] for s in legacy_suites], 'issue nodes:', len(selected), flush=True)
    save(OUT / 'selection-v2.json', {'method': 'Legacy name/file heuristic versus top-eight issue-token-ranked native test nodes',
        'pre_execution_correction': 'Initial inventory included source jinja2/tests.py; now match archived is_test_path rule. Prior selection.json preserved; no behavioral execution preceded correction.',
        'scope': 'Deterministic evidence availability audit; not TestPrune, Gemma selection, or production candidate',
        'legacy_parity': 'Reimplemented string/name matching on exact base test files; no archived verifier execution or 90s/retry behavior',
        'candidate_rule': 'Distinct issue-word body matches + 3 times test-name matches; lexical tie break; max 8 nodes; no tuning',
        'all_selection_before_execution': True, 'source_sha256': sha(Path(__file__)), 'records': records})
    print('Selectors frozen. No test has yet voted on a patch.')


if __name__ == '__main__':
    main()
