"""Harness admission for ext-idris-v24 against v2: the real harness (swegemma / ADK) with a scripted fake model.

Same fake as eval/dev-loop/20261024-c32/cpu_check.py: 34 cheap run_command calls (echo), then a final text.
Expected for both bundles (28 calls / 8 min): 28 calls execute, refusal from call 29, budget_warning from call 18,
and the harness task prompt states "Time allowance: 8 minutes".
Also: eval_config.yaml byte-identical to v2; sampling differs only by temperature 1.0 and top_k 64; tools are v2's minus
the three graph tools; the packaged archive matches the bundle; parser safety.
No inference, no Docker (subprocess sandbox). Run in WSL with a task env python.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261024-c32'))
import cpu_check as c32_check  # noqa: E402  (reuses its fake model, call table and m2_driver episode runner)

m2_driver = c32_check.m2_driver
PACKAGE = ROOT / 'eval/packages/ext-idris-v24-20261027'
GRAPH_TOOLS = ['get_code_neighbors', 'search_similar_code', 'get_code_subgraph']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def task_prompt(trace_path):
    steps = json.loads(trace_path.read_text())['steps']
    return next((json.dumps(s) for s in steps if s.get('source') == 'user'), '')


def tools(bundle):
    lines = (bundle / 'agent.yaml').read_text().splitlines()
    return [l.strip()[2:] for l in lines if l.strip().startswith('- ')]


def main():
    base, cand = ROOT / 'submissions/ext-budgetaware-v2', ROOT / 'submissions/ext-idris-v24'
    sampling_diff = sorted(set((cand / 'configs/sampling.yaml').read_text().splitlines()) ^
                           set((base / 'configs/sampling.yaml').read_text().splitlines()))
    meta = json.loads((PACKAGE / 'package.json').read_text())
    with zipfile.ZipFile(PACKAGE / 'submission.zip') as zipped:
        zipped_members = {n: sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {p.relative_to(cand).as_posix(): sha(p.read_bytes())
                      for p in sorted(cand.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    work = HERE / time.strftime('harness-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result = {}
    for name, bundle in (('ext-budgetaware-v2', base), ('ext-idris-v24', cand)):
        fake = c32_check.Fake()
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        trace = work / name / 'episode/trace.json'
        table = c32_check.call_table(trace)
        prompt = task_prompt(trace)
        result[name] = {'state': row['state'], 'agent_error': row['agent_error'], 'calls_seen': len(table),
                        'executed': sum(r['executed'] for r in table),
                        'first_warning_call': c32_check.first(table, 'warning'),
                        'first_refused_call': c32_check.first(table, 'refused'),
                        'states_8_minutes': '- Time allowance: 8 minutes' in prompt}
        print(name, json.dumps(result[name]), flush=True)
    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                            capture_output=True, text=True).stdout.strip()
    c, k = result['ext-budgetaware-v2'], result['ext-idris-v24']
    checks = {
        'eval_config.yaml byte-identical to v2':
            sha((cand / 'eval_config.yaml').read_bytes()) == sha((base / 'eval_config.yaml').read_bytes()),
        'sampling differs only by temperature 1.0 and top_k 64':
            sampling_diff == ['temperature: 0.2', 'temperature: 1.0', 'top_k: 64'],
        'tools = v2 minus the three graph tools': tools(cand) == [t for t in tools(base) if t not in GRAPH_TOOLS],
        'packaged archive == bundle files == package.json':
            zipped_members == bundle_members == meta['members'] and sha((PACKAGE / 'submission.zip').read_bytes()) == meta['archive_sha256'],
        'parser-safe': 'parser-safe' in parser,
        'both execute 28 calls, refuse from 29':
            c['executed'] == k['executed'] == 28 and c['first_refused_call'] == k['first_refused_call'] == 29,
        'budget_warning from call 18 in both': c['first_warning_call'] == k['first_warning_call'] == 18,
        'both task prompts state 8 minutes': c['states_8_minutes'] and k['states_8_minutes'],
    }
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    (work / 'harness-check.json').write_text(json.dumps({
        'archive_sha256': meta['archive_sha256'], 'sampling_diff': sampling_diff, 'parser': parser,
        'result': result, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
