"""Prepare the owner-authorized body-locator experiment, without inference."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = ROOT / 'submissions/ext-budgetaware-v2'
CAND = ROOT / 'submissions/v2-locator-bodies-20261022'
TASKS = ['click_2397', 'werkzeug_2692', 'cfn-lint_3947', 'cfn-lint_4023']

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def save(p, value):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, default=str)

def members(p):
    return {str(f.relative_to(p)).replace('\\', '/'): sha(f)
            for f in sorted(p.rglob('*')) if f.is_file() and '__pycache__' not in f.parts}

def eligibility():
    sys.path.insert(0, str(ROOT / 'dev/lora'))
    from heldout_exclusions import is_heldout
    from extract_trajectories import reserved_tasks
    prior = json.loads((ROOT/'eval/execution-20261022/training-audit-eligibility.json').read_text())
    sources = [{**s, 'current_sha256': sha(ROOT/s['path'])} for s in prior['sources']]
    assert all(s['sha256'] == s['current_sha256'] for s in sources), 'Exclusion ledger changed'
    roster = json.loads((ROOT/'eval/dev-loop/20261014-morning/lora-inputs/manifest.json').read_text())['roster']
    forbidden = set(reserved_tasks())
    for p in ['experiments/process-v1/policy.json', 'experiments/b00-localization-audit/manifest.json']:
        forbidden.update(json.loads((ROOT/p).read_text())['excluded_task_ids'])
    consumed = set(json.loads((ROOT/'eval/onpolicy-20261013/prepared-2150/training-consumption.json').read_text())['instance_ids'])
    rows = []
    for iid in TASKS:
        row = next(r for r in roster if r['instance_id'] == iid)
        assert iid in consumed and iid not in forbidden and not is_heldout(row), iid
        rows.append({'task': iid, 'repo': row['repo'], 'eligible': True, 'already_exposed': True})
    save(OUT/'eligibility.json', {'at_utc': datetime.now(timezone.utc).isoformat(), 'rows': rows, 'sources': sources})

def build():
    original = (ROOT/'submissions/v2-locator/skills/g4-locate/scripts/install.py').read_text()
    tree = ast.parse(original)
    src = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'LOCATE_SRC' for t in n.targets))
    src = src.replace('LIMIT = 3000', 'LIMIT = min(8000, 4800)  # Preserve whole bodies under the unchanged 5000-char command tool cap.')
    src = src.replace('    return top or os.getcwd()', '    return os.path.realpath(top or os.getcwd())')
    # Git grep does not follow symlinks, but the later source read must also stay inside the tree.
    src = src.replace('        for path, line, text in hits:\n', '        for path, line, text in hits:\n            real = os.path.realpath(os.path.join(ws, path))\n            if os.path.commonpath([ws, real]) != ws or os.path.islink(os.path.join(ws, path)):\n                continue\n')
    src = src.replace('                    syms = symbols(fh.read())', '                    source = fh.read()\n                    source_lines = source.splitlines(keepends=True)\n                    syms = symbols(source)')
    start = src.index('            out.append("  %s %s %s %s') if '            out.append("  %s %s %s %s' in src else src.index('            out.append("  %s %s %s  [')
    end = src.index('            if best_hint is None:', start)
    src = src[:start] + '''            header = "%s %s %s %s  [%s]" % (path, span, kind, qual, ", ".join(sorted(g["terms"])))
            body = "".join(source_lines[start - 1:end]) if kind != "module" else ""
            block = header + "\\n" + body
            # Reserve a little room for the next range; never saw a function in half.
            if body and len("\\n".join(out)) + len(block) + 350 <= LIMIT:
                out.append(block)
            else:
                out.append(header + "\\nRANGE_ONLY: complete body exceeds remaining output allowance; read the stated range.")
''' + src[end:]
    src = src.replace('next: read_file %s start_line=%d end_line=%d, then edit.', 'next, if more context is needed: read_file %s start_line=%d end_line=%d.')
    # Whole blocks only. Headers are short, so dropping trailing blocks cannot split source.
    a = src.index('    text = "\\n".join(out)\n    if len(text) > LIMIT:')
    b = src.index('    return 0', a)
    src = src[:a] + '''    while len("\\n".join(out)) > LIMIT - 45:
        out.pop()
    text = "\\n".join(out)
    print(text)
''' + src[b:]
    ast.parse(src)
    new_installer = original[:original.index('LOCATE_SRC = ')] + 'LOCATE_SRC = ' + repr(src) + '\n\n' + original[original.index('def inside_repository('):]
    new_installer = new_installer.replace('It ranks files and enclosing functions/classes with line ranges; then read only the top range.', 'It returns exact complete bodies within 8000 characters; RANGE_ONLY marks bodies that did not fit.')
    shutil.copytree(BASE, CAND)
    skill = CAND/'skills/g4-locate'
    (skill/'scripts').mkdir(parents=True)
    (skill/'scripts/install.py').write_text(new_installer, encoding='utf-8', newline='\n')
    (skill/'SKILL.md').write_text('''---
name: g4-locate
description: Install a read-only source locator that returns ranked complete Python function bodies, file paths and line ranges within 8000 characters.
---
First call: run_skill_script with skill_name = g4-locate and file_path = scripts/install.py, plain strings and no args. Install once only.
Second call: run_command with one string such as python3 /tmp/locate.py "parse_header HTTPConnection 'invalid header value'".
Use exact identifiers or messages from the issue. Complete bodies are exact source; RANGE_ONLY explicitly marks a body that did not fit. Read a marked range only if needed; otherwise edit from the returned source. The locator never edits the repository.
''', encoding='utf-8', newline='\n')
    p = CAND/'agent.yaml'
    p.write_text(p.read_text().replace('generate_content_config:', 'skills:\n  - skills/g4-locate\ngenerate_content_config:'), encoding='utf-8', newline='\n')
    p = CAND/'prompts/system.md'
    p.write_text(p.read_text().replace('## 2. Locate\n', '''## 2. Locate
- Calls 1-2: install and run g4-locate exactly as its skill instructions specify. It returns complete source bodies; use these directly for editing when sufficient. Read a RANGE_ONLY region only when needed. All skill and lookup calls count against the same 28-call budget.
'''), encoding='utf-8', newline='\n')
    (CAND/'SOURCE.md').write_text('Derived from ext-budgetaware-v2; original Apache 2.0 provenance retained in BASE_SOURCE.md. Only added the g4-locate skill and its prompt instruction. Ranking from v2-locator, with complete-body output, explicit range-only fallback, 8000-character bound and path containment. No task-specific paths or answers.\n', encoding='utf-8')
    shutil.copyfile(BASE/'SOURCE.md', CAND/'BASE_SOURCE.md')
    save(OUT/'candidate-build.json', {'baseline': members(BASE), 'candidate': members(CAND), 'ranking_source_sha256': sha(ROOT/'submissions/v2-locator/skills/g4-locate/scripts/install.py'), 'candidate_path': str(CAND.relative_to(ROOT))})
    (OUT/'locator_source.py').write_text(src, encoding='utf-8', newline='\n')

if __name__ == '__main__':
    eligibility()
    build()
    save(OUT/'authorization.json', {'at_utc': datetime.now(timezone.utc).isoformat(), 'source': 'Owner explicitly requested implementation of the October 22 plan', 'api_additional_usd': 2.0, 'smoke_usd': 0.25, 'local_gpu_hours': 4, 'colab_cu': 40, 'vertex_usd': 0, 'no_inference_after_utc': '2026-10-23T03:30:00Z', 'compute_stop_utc': '2026-10-23T05:30:00Z', 'screen_deadline_utc': '2026-10-22T21:00:00Z', 'repeat_deadline_utc': '2026-10-23T00:00:00Z', 'tasks': TASKS, 'no_automatic_retries': True, 'no_submission_or_promotion': True})
    print('Prepared one candidate and checked exclusions. The butler has not awakened the GPU.')
