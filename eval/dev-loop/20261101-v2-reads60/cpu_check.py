"""CPU check for v2-reads60 against v2: the real harness (swegemma 0.2.11 / ADK 1.36.1) with scripted fake models.

Episodes on the synthetic slug task (eval/dev-loop/20261024-sprint0/m2-parallel-harness/fixture), one script run on
both bundles:
  interface  a git grep -n locate, a ranged read_file (lines 1-5), an open-ended read_file, the fix as one edit_file,
             a targeted test, get_status, submit_patch, final text. Expected: both bundles are offered the same nine
             tools and the same harness task prompt; their system prompts differ by exactly the new HARD LIMITS line; the
             ranged read returns fewer characters than the open-ended one (the rule is prompt-only: the harness still
             serves an open-ended read); the edit resolves the task on both.
  cap        34 echo calls through c32's fake (eval/dev-loop/20261024-c32/cpu_check.py), on v2 and on v2-reads60.
             Expected: 28 execute, refusal from call 29, budget_warning at the same call in both.
Also: bundle bytes differ from v2 only by the one line, the packaged archive matches the bundle, parser safety.
No inference, no Docker (subprocess sandbox). Run in WSL with a task env python, as the 31 Oct v2-shell check.
The first run (cpu-check-20261101T194404) failed one line: it read lines 1-13, but the fixture file is about that long,
so the ranged and open-ended reads both returned the whole file. The ranged read is now lines 1-5; both runs are kept.
"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_spec = importlib.util.spec_from_file_location('t1_check', ROOT / 'eval/dev-loop/20261031-v2-shell/cpu_check.py')
t1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t1)  # reuses its Scripted fake, observations(), the slug fix strings, c32's echo fake and m2_driver
c32_check, m2_driver = t1.c32_check, t1.m2_driver
PACKAGE = ROOT / 'eval/packages/v2-reads60-20261101'
ANCHOR = ('- Never run a full test suite (bare `pytest`, `pytest .`, `unittest discover`). Always name one test file, and '
          'add `-k` when you can.\n')
LINE = ('- Never call `read_file` without both `start_line` and `end_line`, and never ask for more than 60 lines. Find '
        'line numbers first with `git grep -n` or `grep -n`.\n')
INTERFACE = [
    ('run_command', {'command': "git grep -n 'def slugify' -- textkit"}),
    ('read_file', {'filepath': 'textkit/slug.py', 'start_line': 1, 'end_line': 5}),
    ('read_file', {'filepath': 'textkit/slug.py'}),
    ('edit_file', {'filepath': 'textkit/slug.py', 'old_string': t1.OLD, 'new_string': t1.NEW}),
    ('run_command', {'command': 'timeout 150 python -m pytest tests/test_slug.py -x -q'}),
    ('get_status', {}),
    ('submit_patch', {}),
]


def expected_bytes(base):
    prompt = (base / 'prompts/system.md').read_bytes()
    assert prompt.count(ANCHOR.encode()) == 1
    return {'agent.yaml': (base / 'agent.yaml').read_bytes(), 'eval_config.yaml': (base / 'eval_config.yaml').read_bytes(),
            'configs/sampling.yaml': (base / 'configs/sampling.yaml').read_bytes(),
            'prompts/system.md': prompt.replace(ANCHOR.encode(), (ANCHOR + LINE).encode(), 1)}


def main():
    base, cand = ROOT / 'submissions/ext-budgetaware-v2', ROOT / 'submissions/v2-reads60'
    as_specified = {f: (cand / f).read_bytes() == b for f, b in expected_bytes(base).items()}
    meta = json.loads((PACKAGE / 'package.json').read_text())
    with zipfile.ZipFile(PACKAGE / 'submission.zip') as zipped:
        zipped_members = {n: t1.sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {p.relative_to(cand).as_posix(): t1.sha(p.read_bytes())
                      for p in sorted(cand.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result, seen = {}, {}

    for name, bundle in (('interface-v2', base), ('interface', cand)):
        fake = t1.Scripted(INTERFACE)
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        obs = t1.observations(work / name / 'episode/trace.json')
        seen[name] = fake
        result[name] = {
            'state': row['state'], 'agent_error': row['agent_error'], 'patch_files': row['patch_files'],
            'verdict': row['verdict'], 'tool_sets_offered': sorted({json.dumps(t) for t in fake.tools_seen}),
            'requests': len(fake.tools_seen), 'calls': [o[0] for o in obs],
            'observation_chars': [len(o[1]) for o in obs], 'observations': [o[1][:300] for o in obs],
            'system_has_reads_line': LINE.strip() in fake.system}
        print(name, json.dumps({k: v for k, v in result[name].items() if k != 'observations'}), flush=True)

    for name, bundle in (('cap-v2', base), ('cap', cand)):
        fake = c32_check.Fake()
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        table = c32_check.call_table(work / name / 'episode/trace.json')
        result[name] = {'state': row['state'], 'agent_error': row['agent_error'],
                        'echo_calls_seen': sum(r['call'] is not None for r in table),
                        'executed': sum(r['executed'] for r in table),
                        'first_warning_call': c32_check.first(table, 'warning'),
                        'first_refused_call': c32_check.first(table, 'refused')}
        print(name, json.dumps(result[name]), flush=True)

    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                            capture_output=True, text=True).stdout.strip()
    i, iv, c, v = result['interface'], result['interface-v2'], result['cap'], result['cap-v2']
    fs, fv = seen['interface'], seen['interface-v2']
    ranged, open_ended = i['observation_chars'][1], i['observation_chars'][2]
    checks = {
        'bundle == v2 plus exactly the one HARD LIMITS line (agent, eval_config, sampling byte-identical)':
            all(as_specified.values()),
        'packaged archive == bundle files == package.json':
            zipped_members == bundle_members == meta['members']
            and t1.sha((PACKAGE / 'submission.zip').read_bytes()) == meta['archive_sha256'],
        'parser-safe': 'parser-safe' in parser,
        'both bundles are offered the same tool set on every request': i['tool_sets_offered'] == iv['tool_sets_offered']
            and len(i['tool_sets_offered']) == 1,
        'system prompts differ by exactly the new line': i['system_has_reads_line'] and not iv['system_has_reads_line']
            and fs.system.replace(LINE.strip() + '\n', '', 1) == fv.system,
        'harness task prompt identical for both bundles': fs.user == fv.user and fs.user != '',
        'ranged read_file served and shorter than the open-ended one (rule is prompt-only)':
            'error' not in i['observations'][1][:80] and 0 < ranged < open_ended,
        'the scripted calls run in order and the edit resolves the task on both bundles':
            i['calls'] == iv['calls'] == [n for n, _ in INTERFACE] and i['state'] == iv['state'] == 'PASS'
            and i['patch_files'] == iv['patch_files'] == ['textkit/slug.py'],
        'cap: 28 calls execute, refusal from 29, budget_warning at the same call as v2 run alongside':
            c['executed'] == v['executed'] == 28 and c['first_refused_call'] == v['first_refused_call'] == 29
            and c['first_warning_call'] == v['first_warning_call'] is not None,
    }
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}", flush=True)
    (work / 'cpu-check.json').write_text(json.dumps({
        'archive_sha256': meta['archive_sha256'], 'as_specified': as_specified, 'parser': parser,
        'result': result, 'checks': checks}, indent=2))


if __name__ == '__main__':
    main()
