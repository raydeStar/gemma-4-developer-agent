"""CPU check of the staged E4B baseline (11 Nov 2026, Claude Fable 5.2). No inference, no Docker, nothing published.

Part 1, files (runs anywhere):
  bundles   each is v2-reads60 with only the model line changed (and the call cap in c60); packaged archive == bundle
  dataset   the 23 tasks of the finished v2-reads60 screen, in order; two concurrent arms; model_handle is the E4B one
            and is a handle the bench accepts; cap 160 / 165; members.json hashes every file; every other dataset
            file equals the reviewed screen, launch.py differing only in label and evidence slug
  kernel    the reviewed screen kernel but for line 1 and MODEL_HANDLE; metadata but for id, title, code file and
            model source
Part 2, harness (WSL task env; skipped with a note elsewhere): the real harness (swegemma 0.2.11 / adk_submission
0.2.13 / ADK 1.36.1) with the scripted fake model of the grid check, for v2-reads60 and both E4B bundles. The episode
runner is m2_episode.py with exactly one line changed, the registered model alias, written into the work folder.
  admitted  the bundle loads and runs under the alias gemma-4-e4b-it-qat-w4a16-ct; every request names that model
  limits    the cap executes, refusal starts one call later, the warning moves with the cap
  the rest  thinking on at 4096, earlier thoughts re-sent, same tools and system prompt as v2-reads60, and the other
            request parameters equal but for the model name
What this cannot show: that vLLM serves E4B on 4xL4 through the bench.

  wsl -e bash -lc "cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp' &&
    /home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python eval/dev-loop/20261111-e4b/e4b_check.py"
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
ANCHOR = ROOT / 'submissions/v2-reads60'
BUNDLES = json.loads((HERE / 'bundles.json').read_text())
E4B, B31 = 'gemma-4-e4b-it-qat-w4a16-ct', 'gemma-4-31b-it-qat-w4a16-ct'
HANDLE = f'google/gemma-4/other/{E4B}/2'
LABEL_RE = re.compile(r"^LABEL='([^']*)'", re.M)
SLUG_RE = re.compile(r"^EVIDENCE_DATASET='([^']*)'", re.M)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def differing_lines(a, b):
    la, lb = a.split(b'\n'), b.split(b'\n')
    return None if len(la) != len(lb) else [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]


def file_checks():
    checks = {}
    for name, cell in BUNDLES.items():
        d = ROOT / 'submissions' / name
        agent = (ANCHOR / 'agent.yaml').read_bytes().replace(('model: ' + B31).encode(), ('model: ' + E4B).encode())
        evalc = (ANCHOR / 'eval_config.yaml').read_bytes().replace(b'  max_tool_calls: 28', f"  max_tool_calls: {cell['max_tool_calls']}".encode())
        want = {'agent.yaml': agent, 'eval_config.yaml': evalc, 'prompts/system.md': (ANCHOR / 'prompts/system.md').read_bytes(),
                'configs/sampling.yaml': (ANCHOR / 'configs/sampling.yaml').read_bytes()}
        checks[f'{name}: v2-reads60 with only the model line (and the call cap) changed'] = (
            all((d / f).read_bytes() == b for f, b in want.items()) and agent.count(E4B.encode()) == 1 and B31.encode() not in agent)
        pack = ROOT / cell['package']
        meta = json.loads((pack / 'package.json').read_text())
        with zipfile.ZipFile(pack / 'submission.zip') as z:
            zipped = {n: sha(z.read(n)) for n in z.namelist()}
        bundle = {p.relative_to(d).as_posix(): sha(p.read_bytes()) for p in sorted(d.rglob('*')) if p.is_file()}
        parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(d)], capture_output=True, text=True).stdout
        checks[f'{name}: packaged archive == bundle == bundles.json; parser-safe'] = (
            zipped == bundle == meta['members'] and sha((pack / 'submission.zip').read_bytes()) == meta['archive_sha256'] == cell['archive_sha256']
            and 'parser-safe' in parser)

    d, k = HERE / 'run/dataset', HERE / 'run/kernel'
    cells = list(BUNDLES)
    ok = True
    for name in cells:
        with zipfile.ZipFile(ROOT / BUNDLES[name]['package'] / 'submission.zip') as z:
            packed = {n: z.read(n) for n in z.namelist()}
        staged = {p.name[len(name) + 2:].replace('-SLASH-', '/'): p.read_bytes() for p in d.glob(name + '__*')}
        ok &= staged == packed and len(staged) == 5
    checks['run: both arms in the dataset are byte-identical to their packaged archives'] = bool(ok)
    q, ref_q = json.loads((d / 'queue.json').read_text()), json.loads((REF / 'dataset/queue.json').read_text())
    c, ref_c = q['configs']['full54'], ref_q['configs']['full54']
    policy = json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())
    flagged = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())['flagged']
    checks['run: the 23 tasks of the finished v2-reads60 screen, in order; none excluded or flagged'] = (
        c['tasks'] == ref_c['tasks'] == q['full54_tasks'] and len(c['tasks']) == 23
        and not set(c['tasks']) & (set(policy['excluded_task_ids']) | set(flagged)))
    same = all(c[key] == ref_c[key] for key in ('mode', 'task_source', 'bench_dataset', 'heldout_work', 'concurrency',
                                                 'task_parallel', 'time_scale', 'time_scale_by_gpu', 'max_bench_minutes'))
    bench = (d / 'bench_main_gemma.py').read_text(encoding='utf-8')
    checks['run: two concurrent arms; other config as the reviewed screen; cap 160/165; bench_config == queue config'] = (
        same and c['bundles'] == cells and q['execution_cap_minutes'] == 160 and q['hard_cap_minutes'] == 165
        and q['phases'] == ['full54'] and json.loads((d / 'bench_config.json').read_text()) == c)
    checks['run: model_handle is the E4B handle, one the bench accepts, and matches what the bundles declare'] = (
        c['model_handle'] == HANDLE and ref_c['model_handle'] == HANDLE.replace(E4B, B31)
        and "for size in ('31b', '12b', 'e4b', 'e2b')" in bench and "prefix + f'gemma-4-{size}-it-qat-w4a16-ct/2'" in bench
        and Path(HANDLE).parent.name == E4B == BUNDLES[cells[0]]['model'] == BUNDLES[cells[1]]['model'])
    members = json.loads((d / 'members.json').read_text())
    files = {p.name: sha(p.read_bytes()) for p in d.iterdir() if p.name not in ('members.json', 'dataset-metadata.json')}
    checks['run: members.json hashes every dataset file'] = members == files and len(files) == 20
    common = [p.name for p in (REF / 'dataset').iterdir() if '__' not in p.name
              and p.name not in ('members.json', 'queue.json', 'bench_config.json', 'launch.py')]
    launch, ref_launch = (d / 'launch.py').read_bytes(), (REF / 'dataset/launch.py').read_bytes()
    diff = differing_lines(ref_launch, launch)
    changed = [launch.split(b'\n')[i].decode() for i in diff or []]
    label, slug = LABEL_RE.findall(launch.decode()), SLUG_RE.findall(launch.decode())
    others = set()
    for path in (ROOT / 'eval/dev-loop').glob('**/dataset/launch.py'):
        if HERE not in path.parents:
            text = path.read_text(encoding='utf-8', errors='replace')
            others.update(LABEL_RE.findall(text) + SLUG_RE.findall(text))
    checks['run: other dataset files equal the reviewed screen; launch.py differs only in a label and evidence slug no other run uses'] = (
        all((d / f).read_bytes() == (REF / 'dataset' / f).read_bytes() for f in common) and len(common) == 8
        and diff is not None and len(changed) == 2 and changed[0].startswith('LABEL=') and changed[1].startswith('EVIDENCE_DATASET=')
        and len(label) == 1 and len(slug) == 1 and not set(label + slug) & others)
    code = k / 'gemma_e4b_base_l4.py'
    ref_kernel = (REF / 'kernel/gemma_info23_v2_reads60_l4.py').read_bytes()
    kd = differing_lines(ref_kernel, code.read_bytes())
    lines = code.read_bytes().split(b'\n')
    meta, ref_meta = json.loads((k / 'kernel-metadata.json').read_text()), json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    skip = ('id', 'title', 'code_file', 'model_sources')
    checks['run: kernel is the reviewed screen kernel but for line 1 and MODEL_HANDLE; metadata but for id, title, code file, model source'] = (
        kd is not None and len(kd) == 2 and kd[0] == 0 and lines[kd[1]] == ('MODEL_HANDLE = ' + repr(HANDLE)).encode()
        and {x: y for x, y in meta.items() if x not in skip} == {x: y for x, y in ref_meta.items() if x not in skip}
        and meta['id'] == 'raydestar/gemma-e4b-base-l4' and meta['code_file'] == code.name
        and meta['model_sources'] == [f'google/gemma-4/Other/{E4B}/2'] and meta['enable_internet'] is False
        and meta['machine_shape'] == 'NvidiaL4' and 'gemma-4-developer-agent' in meta['competition_sources'])
    return checks


def harness_checks():
    spec = importlib.util.spec_from_file_location('grid_check', ROOT / 'eval/dev-loop/20261109-grid/cpu_check.py')
    grid = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grid)  # brings in the fake model, the request recorder and m2_driver
    driver = grid.m2_driver
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    driver.OUT = work
    source = (Path(driver.__file__).resolve().parent / 'm2_episode.py').read_text(encoding='utf-8')
    old = f"    alias = '{B31}'\n"
    assert source.count(old) == 1
    runner = work / 'e4b_episode.py'
    runner.write_text(source.replace(old, f"    alias = '{E4B}'\n"), encoding='utf-8', newline='\n')
    real_popen, use_e4b = subprocess.Popen, [False]

    def popen(args, *a, **kw):
        if use_e4b[0] and isinstance(args, list):
            args = [str(runner) if str(x).endswith('m2_episode.py') else x for x in args]
        return real_popen(args, *a, **kw)

    driver.subprocess.Popen = popen
    try:
        result = {grid.ANCHOR: grid.episode(grid.ANCHOR, work)}
        use_e4b[0] = True
        for name in BUNDLES:
            result[name] = grid.episode(name, work)
    finally:
        driver.subprocess.Popen = real_popen
    a = result[grid.ANCHOR]
    checks = {f'{grid.ANCHOR}: 28 calls execute, refusal from 29, thinking on at 4096 (the reference episode)':
              a['executed'] == 28 and a['first_refused_call'] == 29 and a['thinking_seen'] == [[True, 4096]]}
    strip = lambda params: sorted(json.dumps({k: v for k, v in json.loads(p).items() if k != 'model'}, sort_keys=True) for p in params)
    models = lambda params: sorted({json.loads(p).get('model') for p in params})
    for name, cell in BUNDLES.items():
        r, cap = result[name], cell['max_tool_calls']
        print(name, json.dumps({k: r[k] for k in ('state', 'agent_error', 'executed', 'first_warning_call', 'first_refused_call',
                                                  'thinking_seen', 'later_requests', 'later_requests_carrying_thoughts')}), flush=True)
        checks[f'{name}: admitted under the E4B alias; every request names that model'] = (
            r['agent_requests'] > 0 and models(r['other_params']) == [E4B] and models(a['other_params']) == [B31])
        checks[f'{name}: {cap} calls execute, refusal from {cap + 1}, warning {cap - 28} calls after the anchor'] = (
            r['executed'] == cap and r['first_refused_call'] == cap + 1
            and a['first_warning_call'] is not None and r['first_warning_call'] == a['first_warning_call'] + cap - 28)
        checks[f'{name}: thinking on at 4096 and earlier thoughts re-sent in every later request'] = (
            r['thinking_seen'] == [[True, 4096]] and r['later_requests'] > 0 and r['later_requests_carrying_thoughts'] == r['later_requests'])
        checks[f'{name}: same tools and system prompt as v2-reads60; other request parameters equal but for the model'] = (
            r['tools'] == a['tools'] and r['system_sha256'] == a['system_sha256'] and strip(r['other_params']) == strip(a['other_params']))
    return checks, result, work


def main():
    checks = file_checks()
    out = HERE / 'e4b-check.json'
    try:
        import swegemma  # noqa: F401
    except ImportError:
        print('NOTE harness part skipped: swegemma is not importable here (run in the WSL task env)')
        result = None
    else:
        hc, result, work = harness_checks()
        checks.update(hc)
        out = work / 'e4b-check.json'
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    print(f"{sum(map(bool, checks.values()))}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}"
          + ('' if result else ' (files only)'), flush=True)
    out.write_text(json.dumps({'checks': checks, 'result': result}, indent=1))


if __name__ == '__main__':
    main()
