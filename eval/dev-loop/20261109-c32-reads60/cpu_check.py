"""CPU check for v2-c32-reads60 against v2-c32: the real harness (swegemma 0.2.11 / ADK 1.36.1) with scripted fake models.

v2-c32-reads60 is v2-c32 (max_tool_calls 32) plus v2-reads60's one HARD LIMITS line. The 14 Nov full54 pair runs it
against v2-c32 (owner, 9 Nov: "Yes, switch it"), so v2-c32 is the control run alongside here.

Episodes on the synthetic slug task (eval/dev-loop/20261024-sprint0/m2-parallel-harness/fixture), the 1 Nov v2-reads60
script run on both bundles:
  interface  a git grep -n locate, a ranged read_file (lines 1-5), an open-ended read_file, the fix as one edit_file,
             a targeted test, get_status, submit_patch, final text. Expected: both bundles are offered the same nine
             tools and the same harness task prompt; their system prompts differ by exactly the reads line; the ranged
             read returns fewer characters than the open-ended one (the rule is prompt-only); the edit resolves the task.
  cap        34 echo calls through c32's fake (eval/dev-loop/20261024-c32/cpu_check.py), on v2-c32 and v2-c32-reads60.
             Expected: 32 execute, refusal from call 33, budget_warning at the same call in both.
Also: bundle bytes are v2-c32's plus exactly the one line, the prompt is v2-reads60's byte for byte, the packaged
archive matches the bundle, parser safety. No inference, no Docker (subprocess sandbox). Run in WSL with a task env
python, as the 1 Nov v2-reads60 check:
  wsl -e bash -lc "cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp' &&
    /home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python eval/dev-loop/20261109-c32-reads60/cpu_check.py"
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
_spec = importlib.util.spec_from_file_location('reads60_check', ROOT / 'eval/dev-loop/20261101-v2-reads60/cpu_check.py')
r60 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r60)  # reuses its INTERFACE script, ANCHOR/LINE, and (via T1's check) the fakes and m2_driver
t1, c32_check, m2_driver = r60.t1, r60.c32_check, r60.m2_driver
PACKAGE = ROOT / 'eval/packages/v2-c32-reads60-20261109'


def main():
    base, cand = ROOT / 'submissions/v2-c32', ROOT / 'submissions/v2-c32-reads60'
    as_specified = {f: (cand / f).read_bytes() == b for f, b in r60.expected_bytes(base).items()}
    prompt_is_reads60 = (cand / 'prompts/system.md').read_bytes() == (ROOT / 'submissions/v2-reads60/prompts/system.md').read_bytes()
    meta = json.loads((PACKAGE / 'package.json').read_text())
    with zipfile.ZipFile(PACKAGE / 'submission.zip') as zipped:
        zipped_members = {n: t1.sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {p.relative_to(cand).as_posix(): t1.sha(p.read_bytes())
                      for p in sorted(cand.rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    result, seen = {}, {}

    for name, bundle in (('interface-c32', base), ('interface', cand)):
        fake = t1.Scripted(r60.INTERFACE)
        row = m2_driver.episode(name, 'synthetic', str(bundle), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        obs = t1.observations(work / name / 'episode/trace.json')
        seen[name] = fake
        result[name] = {
            'state': row['state'], 'agent_error': row['agent_error'], 'patch_files': row['patch_files'],
            'verdict': row['verdict'], 'tool_sets_offered': sorted({json.dumps(t) for t in fake.tools_seen}),
            'requests': len(fake.tools_seen), 'calls': [o[0] for o in obs],
            'observation_chars': [len(o[1]) for o in obs], 'observations': [o[1][:300] for o in obs],
            'system_has_reads_line': r60.LINE.strip() in fake.system}
        print(name, json.dumps({k: v for k, v in result[name].items() if k != 'observations'}), flush=True)

    for name, bundle in (('cap-c32', base), ('cap', cand)):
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
    i, ic, c, v = result['interface'], result['interface-c32'], result['cap'], result['cap-c32']
    fs, fc = seen['interface'], seen['interface-c32']
    ranged, open_ended = i['observation_chars'][1], i['observation_chars'][2]
    checks = {
        'bundle == v2-c32 plus exactly the one HARD LIMITS line (agent, eval_config, sampling byte-identical)':
            all(as_specified.values()),
        'prompt == v2-reads60 prompt byte for byte': prompt_is_reads60,
        'packaged archive == bundle files == package.json':
            zipped_members == bundle_members == meta['members']
            and t1.sha((PACKAGE / 'submission.zip').read_bytes()) == meta['archive_sha256'],
        'parser-safe': 'parser-safe' in parser,
        'both bundles are offered the same tool set on every request': i['tool_sets_offered'] == ic['tool_sets_offered']
            and len(i['tool_sets_offered']) == 1,
        'system prompts differ by exactly the new line': i['system_has_reads_line'] and not ic['system_has_reads_line']
            and fs.system.replace(r60.LINE.strip() + '\n', '', 1) == fc.system,
        'harness task prompt identical for both bundles': fs.user == fc.user and fs.user != '',
        'ranged read_file served and shorter than the open-ended one (rule is prompt-only)':
            'error' not in i['observations'][1][:80] and 0 < ranged < open_ended,
        'the scripted calls run in order and the edit resolves the task on both bundles':
            i['calls'] == ic['calls'] == [n for n, _ in r60.INTERFACE] and i['state'] == ic['state'] == 'PASS'
            and i['patch_files'] == ic['patch_files'] == ['textkit/slug.py'],
        'cap: 32 calls execute, refusal from 33, budget_warning at the same call as v2-c32 run alongside':
            c['executed'] == v['executed'] == 32 and c['first_refused_call'] == v['first_refused_call'] == 33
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
