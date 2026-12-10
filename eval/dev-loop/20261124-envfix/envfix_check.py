"""CPU check of the staged env-fix pair (24 Nov 2026, Claude Fable 5.2). No inference, no Docker, nothing published.

Part 1, files and the script itself (runs anywhere):
  bundle    v2-reads60 with only the two `skills:` lines, the SETUP block, the two skill files and SOURCE.md changed;
            packaged archive == bundle == package.json == bundles.json; parser-safe
  payloads  decode to the pulled stand-ins byte for byte; hashes as in the public notebook; envfix.py parses as
            Python 3.8 and imports the standard library only
  script    in a throwaway venv: a missing site-packages gives ENVFIX_FAILED with exit 0; a library that is already
            there is left alone; a clean run gives ENVFIX_DONE with both files at the pulled hashes; a second run
            gives ENVFIX_SKIPPED; the stand-ins compare strictly and raise on options they do not implement
  dataset   both arms byte-identical to their archives; the 23 tasks of the finished v2-reads60 screen, in order; two
            concurrent arms; cap 185 / 190; members.json hashes every file; every other dataset file equals the
            reviewed screen, launch.py differing only in label and evidence slug
  kernel    the reviewed screen kernel but for line 1; metadata but for id, title and code file
Part 2, harness (WSL task env; skipped with a note elsewhere): the real harness with no model behind it.
  compile   validate_directory and compile_submission accept the bundle; the skill and its script are discovered
  skill     the compiled run_skill_script tool on a bench-like sandbox whose python3 is a throwaway venv returns
            ENVFIX_DONE, then ENVFIX_SKIPPED, and leaves the workspace clean
  episode   one scripted fake-model episode each for v2-reads60 and the candidate: 28 calls execute, refusal from 29,
            thinking on at 4096, the anchor's tools all present plus run_skill_script, other request parameters equal
What this cannot show: that the real model makes the call, and anything about the scorer.

  wsl -e bash -lc "cd '/mnt/c/Users/Ayric/Documents/ChatGPT/Gemma 4 31B harness comp' &&
    /home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python eval/dev-loop/20261124-envfix/envfix_check.py"
"""
import ast
import asyncio
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
ANCHOR, NAME = 'v2-reads60', 'v2-reads60-envfix'
BASE, BUNDLE = ROOT / 'submissions' / ANCHOR, ROOT / 'submissions' / NAME
SCRIPT = BUNDLE / 'skills/envfix/scripts/envfix.py'
STANDINS = ROOT / 'research/external/20261124-locbench-standins'
BUNDLES = json.loads((HERE / 'bundles.json').read_text())
ANCHOR_SHA = 'e04d2560c5a48dbbb42faaf57a44e2071c2d5499357409cda90d2f364c9bec1b'
NOTEBOOK_PREFIX = {'inline_snapshot.py': 'fa54a248', 'dirty_equals.py': 'c44e080e'}
LABEL_RE = re.compile(r"^LABEL='([^']*)'", re.M)
SLUG_RE = re.compile(r"^EVIDENCE_DATASET='([^']*)'", re.M)
SEMANTICS = '''
from inline_snapshot import snapshot, Is
from dirty_equals import IsDict, IsInt, IsOneOf, IsPartialDict, IsStr
assert snapshot({'a': 1}) == {'a': 1} and snapshot(5) != 6 and Is(3) == 3 and Is(3) != 4
assert {'a': 1} == IsDict(a=1) and {'a': 2} != IsDict(a=1) and {'a': 1, 'b': 2} != IsDict(a=1)
assert {'a': 1, 'b': 2} == IsPartialDict(a=1) and {'b': 2} != IsPartialDict(a=1)
assert 'x' == IsStr() and 1 != IsStr() and 3 == IsInt(gt=2) and 3 != IsInt(gt=3) and True != IsInt()
assert 2 == IsOneOf(1, 2) and 3 != IsOneOf(1, 2) and 'x' == (IsStr() | IsInt()) and 'x' != ~IsStr()
try:
    IsStr(case='upper')
except NotImplementedError:
    print('SEMANTICS_OK')
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def differing_lines(a, b):
    la, lb = a.split(b'\n'), b.split(b'\n')
    return None if len(la) != len(lb) else [i for i, (x, y) in enumerate(zip(la, lb)) if x != y]


def tree(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(d.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}


def make_venv(folder):
    subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(folder)], check=True, capture_output=True)
    python = folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    purelib = subprocess.run([str(python), '-c', "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                             check=True, capture_output=True, text=True).stdout.strip()
    return python, Path(purelib)


def run_script(python, *prefix):
    r = subprocess.run([str(python), *prefix, str(SCRIPT)] if not prefix else [str(python), *prefix],
                       capture_output=True, text=True, cwd=tempfile.gettempdir())
    lines = [line for line in r.stdout.splitlines() if line.strip()]
    return r.returncode, (json.loads(lines[-1]) if len(lines) == 1 else {'raw': r.stdout, 'stderr': r.stderr})


def bundle_checks():
    checks = {}
    base, new = tree(BASE), tree(BUNDLE)
    agent_added = b'skills:\n  - skills/envfix\n'
    prompt, old_prompt = new['prompts/system.md'], base['prompts/system.md']
    start, end = prompt.index(b'# SETUP'), prompt.index(b'# CALL PLAN\n')
    checks[f'{NAME}: {ANCHOR} with only two skills lines, one SETUP block, two skill files and SOURCE.md changed'] = (
        sorted(new) == sorted(list(base) + ['skills/envfix/SKILL.md', 'skills/envfix/scripts/envfix.py'])
        and new['agent.yaml'].replace(agent_added, b'') == base['agent.yaml'] and new['agent.yaml'].count(agent_added) == 1
        and prompt[:start] + prompt[end:] == old_prompt and prompt.count(b'# SETUP') == 1
        and new['eval_config.yaml'] == base['eval_config.yaml'] and new['configs/sampling.yaml'] == base['configs/sampling.yaml']
        and new['SOURCE.md'].endswith(base['SOURCE.md'][base['SOURCE.md'].index(b'\n---\n'):]))
    cell = BUNDLES[NAME]
    pack = ROOT / cell['package']
    meta = json.loads((pack / 'package.json').read_text())
    with zipfile.ZipFile(pack / 'submission.zip') as z:
        zipped = {n: sha(z.read(n)) for n in z.namelist()}
    parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(BUNDLE)], capture_output=True, text=True).stdout
    checks[f'{NAME}: packaged archive == bundle == package.json == bundles.json; 7 files; parser-safe'] = (
        zipped == {n: sha(b) for n, b in new.items()} == meta['members'] and len(zipped) == 7
        and sha((pack / 'submission.zip').read_bytes()) == meta['archive_sha256'] == cell['archive_sha256'] and 'parser-safe' in parser)

    source = SCRIPT.read_text(encoding='utf-8')
    module = ast.parse(source, feature_version=(3, 8))
    names = {}
    for node in module.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ('PAYLOADS', 'SHA256'):
            names[node.targets[0].id] = ast.literal_eval(node.value)
    decoded = {n: base64.b64decode(''.join(chunks)) for n, chunks in names['PAYLOADS'].items()}
    checks['payloads decode to the pulled stand-ins byte for byte; hashes as printed in the public notebook'] = (
        sorted(decoded) == sorted(NOTEBOOK_PREFIX) and all(
            decoded[n] == (STANDINS / n).read_bytes() and sha(decoded[n]) == names['SHA256'][n]
            and names['SHA256'][n].startswith(NOTEBOOK_PREFIX[n]) for n in decoded))
    imported = sorted({a.name.split('.')[0] for node in ast.walk(module) if isinstance(node, ast.Import) for a in node.names}
                      | {node.module.split('.')[0] for node in ast.walk(module) if isinstance(node, ast.ImportFrom)})
    checks['envfix.py parses as Python 3.8 and imports the standard library only'] = (
        imported == ['base64', 'hashlib', 'importlib', 'json', 'os', 'sysconfig'])
    return checks, decoded


def script_checks(decoded):
    checks = {}
    work = Path(tempfile.mkdtemp(prefix='envfix_check_'))
    try:
        python, purelib = make_venv(work / 'venv')
        missing = str(work / 'no-such-dir')
        code, out = run_script(python, '-c', ('import runpy, sysconfig; real = sysconfig.get_paths; '
                                              f'sysconfig.get_paths = lambda *a, **k: dict(real(*a, **k), purelib={missing!r}); '
                                              f'runpy.run_path({str(SCRIPT)!r}, run_name="__main__")'))
        checks['script: an unwritable site-packages gives ENVFIX_FAILED, exit 0, nothing written'] = (
            code == 0 and out.get('status') == 'ENVFIX_FAILED' and out.get('installed') == [] and len(out.get('errors', [])) == 2
            and out.get('verified') is False and not any((purelib / n).exists() for n in decoded))

        (purelib / 'inline_snapshot').mkdir()
        (purelib / 'inline_snapshot/__init__.py').write_text('REAL = True\n')
        code, out = run_script(python)
        checks['script: a library that already imports is left alone; only the missing one is written'] = (
            code == 0 and out.get('status') == 'ENVFIX_DONE' and out.get('installed') == ['dirty_equals.py']
            and not (purelib / 'inline_snapshot.py').exists() and (purelib / 'dirty_equals.py').read_bytes() == decoded['dirty_equals.py'])
        shutil.rmtree(purelib / 'inline_snapshot')
        (purelib / 'dirty_equals.py').unlink()

        before = sorted(p.name for p in purelib.iterdir())
        code, out = run_script(python)
        added = sorted(set(p.name for p in purelib.iterdir() if p.name != '__pycache__') - set(before))
        checks['script: a clean run gives ENVFIX_DONE and adds exactly the two files, at the pulled hashes'] = (
            code == 0 and out == {'status': 'ENVFIX_DONE', 'installed': ['dirty_equals.py', 'inline_snapshot.py'], 'verified': True, 'errors': []}
            and added == ['dirty_equals.py', 'inline_snapshot.py'] and all((purelib / n).read_bytes() == decoded[n] for n in decoded))
        code2, out2 = run_script(python)
        checks['script: a second run gives ENVFIX_SKIPPED and writes nothing'] = (
            code2 == 0 and out2 == {'status': 'ENVFIX_SKIPPED'}
            and sorted(set(p.name for p in purelib.iterdir() if p.name != '__pycache__') - set(before)) == added)
        sem = subprocess.run([str(python), '-c', SEMANTICS], capture_output=True, text=True, cwd=str(work))
        checks['stand-ins: comparisons are strict and an option they do not implement raises'] = (
            sem.returncode == 0 and sem.stdout.strip() == 'SEMANTICS_OK')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return checks


def stage_checks():
    checks = {}
    d, k = HERE / 'run/dataset', HERE / 'run/kernel'
    ok = sha((ROOT / 'eval/packages/v2-reads60-20261101/submission.zip').read_bytes()) == ANCHOR_SHA
    for arm, package, count in ((ANCHOR, ROOT / 'eval/packages/v2-reads60-20261101', 5), (NAME, ROOT / BUNDLES[NAME]['package'], 7)):
        with zipfile.ZipFile(package / 'submission.zip') as z:
            packed = {n: z.read(n) for n in z.namelist()}
        staged = {p.name[len(arm) + 2:].replace('-SLASH-', '/'): p.read_bytes() for p in d.glob(arm + '__*')}
        ok &= staged == packed and len(staged) == count
    checks['run: both arms in the dataset are byte-identical to their packaged archives (v2-reads60 e04d2560)'] = bool(ok)
    q, ref_q = json.loads((d / 'queue.json').read_text()), json.loads((REF / 'dataset/queue.json').read_text())
    c, ref_c = q['configs']['full54'], ref_q['configs']['full54']
    policy = json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())
    flagged = json.loads((ROOT / 'eval/dev-loop/screen_tasks.json').read_text())['flagged']
    checks['run: the 23 tasks of the finished v2-reads60 screen, in order; none excluded or flagged'] = (
        c['tasks'] == ref_c['tasks'] == q['full54_tasks'] and len(c['tasks']) == 23
        and not set(c['tasks']) & (set(policy['excluded_task_ids']) | set(flagged)))
    same = all(c[key] == ref_c[key] for key in ('mode', 'task_source', 'bench_dataset', 'heldout_work', 'concurrency', 'task_parallel',
                                                 'model_handle', 'time_scale', 'time_scale_by_gpu', 'max_bench_minutes'))
    checks['run: arms [v2-reads60, v2-reads60-envfix], two concurrent; other config as the reviewed screen; cap 185/190'] = (
        same and c['bundles'] == [ANCHOR, NAME] and c['concurrency'] == 2 and c['task_parallel'] == 1
        and q['execution_cap_minutes'] == 185 and q['hard_cap_minutes'] == 190 and q['phases'] == ['full54']
        and json.loads((d / 'bench_config.json').read_text()) == c)
    members = json.loads((d / 'members.json').read_text())
    files = {p.name: sha(p.read_bytes()) for p in d.iterdir() if p.name not in ('members.json', 'dataset-metadata.json')}
    checks['run: members.json hashes every dataset file'] = members == files and len(files) == 22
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
    code = k / 'gemma_envfix_reads60_l4.py'
    kd = differing_lines((REF / 'kernel/gemma_info23_v2_reads60_l4.py').read_bytes(), code.read_bytes())
    meta, ref_meta = json.loads((k / 'kernel-metadata.json').read_text()), json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    skip = ('id', 'title', 'code_file')
    checks['run: kernel is the reviewed screen kernel but for line 1; metadata but for id, title and code file'] = (
        kd == [0] and {x: y for x, y in meta.items() if x not in skip} == {x: y for x, y in ref_meta.items() if x not in skip}
        and meta['id'] == 'raydestar/gemma-envfix-reads60-l4' and meta['code_file'] == code.name and meta['enable_internet'] is False
        and meta['machine_shape'] == 'NvidiaL4' and 'gemma-4-developer-agent' in meta['competition_sources'])
    return checks


def harness_checks():
    os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true', CUDA_VISIBLE_DEVICES='')
    sys.path.insert(0, str(ROOT / 'dev'))
    import test_skill_bundles as tsb
    from adk_eval_core.sandbox import AdkSandboxCodeExecutor
    from adk_submission import ModelRegistry, compile_submission, validate_directory
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import build_submission_limits
    from swegemma.harness.agent_runner import _wrap_skill_toolset_tools
    from swegemma.tools import create_tools

    checks = {}
    work = Path(tempfile.mkdtemp(prefix='envfix_h_', dir=Path.home()))
    try:
        python, purelib = make_venv(work / 'venv')
        repo, tmp = work / 'workspace', work / 'tmp'
        repo.mkdir()
        tmp.mkdir()
        tsb.make_repo(repo)

        class VenvSandbox(tsb.BenchSandbox):
            def run_command(self, cmd, timeout=60):
                self.commands.append(cmd)
                cmd = re.sub(r'(?<![\w.-])/tmp(?![\w.-])', str(self.tmp), cmd)
                cmd = re.sub(r'(?<![\w.-])/workspace(?![\w.-])', str(self.ws), cmd)
                env = {**os.environ, 'TMPDIR': str(self.tmp), 'PATH': str(python.parent) + os.pathsep + os.environ.get('PATH', '')}
                env.pop('PYTHONPATH', None)
                r = subprocess.run(['/bin/bash', '-c', cmd], cwd=self.ws, env=env, capture_output=True, text=True, timeout=timeout)
                return SimpleNamespace(stdout=r.stdout, stderr=r.stderr, exit_code=r.returncode, status='ok')

        sandbox = VenvSandbox(repo, tmp)
        limits, generation = build_submission_limits()
        validate_directory(BUNDLE, limits=limits)
        registry, alias = ModelRegistry(), 'gemma-4-31b-it-qat-w4a16-ct'
        registry.register(alias, LiteLlm(model='openai/' + alias, api_base='http://127.0.0.1:1/v1', api_key='unused'))
        agent = compile_submission(submission_dir=BUNDLE, tool_registry=create_tools(SimpleNamespace()), model_registry=registry,
                                   limits=limits, generation_constraints=generation,
                                   code_executor=AdkSandboxCodeExecutor(sandbox=sandbox, timeout_seconds=120))
        _wrap_skill_toolset_tools(agent)
        toolsets = [t for t in agent.tools if type(t).__name__ == 'SkillToolset']
        tools = {t.name: t for t in toolsets[0]._tools} if toolsets else {}
        skill = toolsets[0]._get_skill('envfix') if toolsets else None
        checks['harness: the bundle validates and compiles; skill envfix and scripts/envfix.py are discovered'] = (
            len(toolsets) == 1 and skill is not None and skill.resources.list_scripts() == ['envfix.py']
            and 'run_skill_script' in tools and getattr(tools['run_skill_script'], '_swegemma_wrapped', False)
            and 'scripts/envfix.py' in agent.instruction)

        def call():
            context = SimpleNamespace(invocation_id='cpu-test', _invocation_context=None)
            return asyncio.run(tools['run_skill_script'].run_async(
                args={'skill_name': 'envfix', 'file_path': 'scripts/envfix.py'}, tool_context=context))

        first, second = call(), call()
        print('skill call 1', json.dumps(first)[:400], flush=True)
        print('skill call 2', json.dumps(second)[:400], flush=True)
        status = lambda r: json.loads(r['stdout'].strip().splitlines()[-1]).get('status') if r.get('stdout', '').strip() else None
        want = {n: sha((STANDINS / n).read_bytes()) for n in NOTEBOOK_PREFIX}
        checks['harness: the compiled run_skill_script returns ENVFIX_DONE, then ENVFIX_SKIPPED; files land in python3\'s site-packages'] = (
            first.get('status') == 'success' and status(first) == 'ENVFIX_DONE' and second.get('status') == 'success'
            and status(second) == 'ENVFIX_SKIPPED' and all(sha((purelib / n).read_bytes()) == h for n, h in want.items()))
        checks['harness: the workspace is left clean (no wrapper file, no stand-in in the repository)'] = (
            tsb.git(repo, 'status', '--porcelain', '--untracked-files=all') == '')
    finally:
        shutil.rmtree(work, ignore_errors=True)

    spec = importlib.util.spec_from_file_location('grid_check', ROOT / 'eval/dev-loop/20261109-grid/cpu_check.py')
    grid = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grid)  # brings in the fake model, the request recorder and m2_driver
    run = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    run.mkdir()
    grid.m2_driver.OUT = run
    result = {name: grid.episode(name, run) for name in (ANCHOR, NAME)}
    a, r = result[ANCHOR], result[NAME]
    for name in result:
        print(name, json.dumps({k: result[name][k] for k in ('state', 'agent_error', 'executed', 'first_warning_call', 'first_refused_call',
                                                              'thinking_seen', 'later_requests', 'later_requests_carrying_thoughts')}), flush=True)
    tool_names = lambda t: sorted(x if isinstance(x, str) else json.dumps(x, sort_keys=True) for x in (t or []))
    extra = sorted(set(tool_names(r['tools'])) - set(tool_names(a['tools'])))
    print('tools added by the skill:', [e[:80] for e in extra], flush=True)
    checks[f'{ANCHOR}: 28 calls execute, refusal from 29, thinking on at 4096 (the reference episode)'] = (
        a['executed'] == 28 and a['first_refused_call'] == 29 and a['thinking_seen'] == [[True, 4096]])
    checks[f'{NAME}: 28 calls execute, refusal from 29, warning at the same call, thinking on at 4096, thoughts re-sent'] = (
        r['executed'] == 28 and r['first_refused_call'] == 29 and r['first_warning_call'] == a['first_warning_call']
        and r['thinking_seen'] == [[True, 4096]] and r['later_requests'] > 0 and r['later_requests_carrying_thoughts'] == r['later_requests'])
    checks[f'{NAME}: every v2-reads60 tool is present, run_skill_script is added, other request parameters are equal'] = (
        set(tool_names(a['tools'])) <= set(tool_names(r['tools'])) and any('run_skill_script' in e for e in extra)
        and r['other_params'] == a['other_params'])
    return checks, result, run


def main():
    checks, decoded = bundle_checks()
    checks.update(script_checks(decoded))
    checks.update(stage_checks())
    out = HERE / 'envfix-check.json'
    try:
        import swegemma  # noqa: F401
    except ImportError:
        print('NOTE harness part skipped: swegemma is not importable here (run in the WSL task env)')
        result = None
    else:
        hc, result, work = harness_checks()
        checks.update(hc)
        out = work / 'envfix-check.json'
    for name, ok in checks.items():
        print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    print(f"{sum(map(bool, checks.values()))}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}"
          + ('' if result else ' (files only)'), flush=True)
    out.write_text(json.dumps({'checks': checks, 'result': result}, indent=1, default=str))


if __name__ == '__main__':
    main()
