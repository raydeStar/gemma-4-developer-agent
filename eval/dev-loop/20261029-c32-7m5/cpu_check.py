"""CPU check for v2-c32-7m5 against v2-c32: the real harness (swegemma / ADK) with a scripted fake model.

Same fake as eval/dev-loop/20261024-c32/cpu_check.py: 34 cheap run_command calls (echo), then a final text.
Expected for both bundles: 32 calls execute, refusal from call 33, budget_warning from call 22.
Candidate only: the harness task prompt states "Time allowance: 7.5 minutes" (control: 8), i.e. the harness takes a
non-integer minute limit from eval_config.yaml. Adapted 2026-10-29 from eval/dev-loop/20261026-c32-7m/cpu_check.py.
Also: bundle byte-identity outside eval_config.yaml, the packaged archive matches the bundle, parser safety.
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
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261024-c32'))
import cpu_check as c32_check  # noqa: E402  (reuses its fake model, call table and m2_driver episode runner)

m2_driver = c32_check.m2_driver
PACKAGE = ROOT / 'eval/packages/v2-c32-7m5-20261029'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def task_prompt(trace_path):
    steps = json.loads(trace_path.read_text())['steps']
    return next((json.dumps(s) for s in steps if s.get('source') == 'user'), '')


def main():
    base, cand = ROOT / 'submissions/v2-c32', ROOT / 'submissions/v2-c32-7m5'
    identical = {f: sha((base / f).read_bytes()) == sha((cand / f).read_bytes())
                 for f in ['agent.yaml', 'configs/sampling.yaml', 'prompts/system.md']}
    cfg_diff = [l for l in (cand / 'eval_config.yaml').read_text().splitlines()
                if l not in (base / 'eval_config.yaml').read_text().splitlines()]
    meta = json.loads((PACKAGE / 'package.json').read_text())
    with zipfile.ZipFile(PACKAGE / 'submission.zip') as zipped:
        zipped_members = {n: sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {p.relative_to(cand).as_posix(): sha(p.read_bytes())
                      for p in sorted(cand.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result = {}
    for name, bundle in (('v2-c32', base), ('v2-c32-7m5', cand)):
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
                        'states_7_5_minutes': '- Time allowance: 7.5 minutes' in prompt,
                        'states_8_minutes': '- Time allowance: 8 minutes' in prompt}
        print(name, json.dumps(result[name]), flush=True)
    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                            capture_output=True, text=True).stdout.strip()
    c, k = result['v2-c32'], result['v2-c32-7m5']
    checks = {
        'only max_time_minutes differs (agent, sampling, prompt byte-identical to v2-c32)':
            all(identical.values()) and cfg_diff == ['  max_time_minutes: 7.5'],
        'packaged archive == bundle files == package.json':
            zipped_members == bundle_members == meta['members'] and sha((PACKAGE / 'submission.zip').read_bytes()) == meta['archive_sha256'],
        'parser-safe': 'parser-safe' in parser,
        'both execute 32 calls, refuse from 33':
            c['executed'] == k['executed'] == 32 and c['first_refused_call'] == k['first_refused_call'] == 33,
        'budget_warning from call 22 in both': c['first_warning_call'] == k['first_warning_call'] == 22,
        'candidate prompt states 7.5 minutes, control 8': k['states_7_5_minutes'] and not k['states_8_minutes']
            and c['states_8_minutes'] and not c['states_7_5_minutes'],
    }
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({
        'archive_sha256': meta['archive_sha256'], 'identical': identical, 'cfg_diff': cfg_diff, 'parser': parser,
        'result': result, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
