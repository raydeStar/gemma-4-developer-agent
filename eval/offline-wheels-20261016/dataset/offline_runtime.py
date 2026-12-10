"""Offline runtime for the internet-off Kaggle 4xL4 kernels (competition attached, so no internet).

Goal: reproduce Colab's runtime layout without a network, because the Colab layout is the one that grades correctly.
On Colab, /content/py312 was a venv holding only the harness (vllm, torch, swegemma, adk, litellm and their
dependencies: 247 distributions), built on a Python 3.12 whose own site directory was nearly empty. Task envs saw
the harness through /content/py312's site-packages, and swegemma's sandbox venvs (system_site_packages=True) saw
an empty system site. On hosted, tests run in per-task Docker images that hold none of the scorer image's packages.

History on Kaggle:
  v3: base = the image's /usr/bin/python3. Its packages live in */dist-packages, which bench_heldout.site_packages()
      ignores, so task envs saw no harness.
  v4: dist-packages linked in. Task envs and sandboxes then saw all ~970 image packages, including pytest11 plugins
      such as langsmith. These broke collection, and 100 of the 108 test runs exited with code 1.
Now:
  1. The image's Python gets the competition wheelhouse exactly as the starter installs it, plus uv/py-spy from this
     dataset (`pip --no-index`). The kernel process itself keeps using the image Python.
  2. A standalone CPython 3.12.13 (python-build-standalone, shipped here as a .tar.gz.bin so Kaggle does not unpack
     it) is extracted to /content/cpython. Its site directory holds only pip. This is the root interpreter of every
     venv below, so a sandbox venv's system site is that clean directory, not the image's dist-packages.
  3. /content/py312 = `uv venv` from that CPython. Its site-packages is a symlink farm of exactly the distributions
     named in harness-closure.json (Colab's /content/py312 pip freeze), taken from the image's installed copies
     using each distribution's RECORD. Top-level names shared with a non-harness distribution, such as the google/
     namespace, are linked one level deeper, so nothing outside the list becomes importable. Missing from the image
     is pytest-timeout 2.4.0, which Colab had; it is installed into /content/py312 from this dataset.
  4. uv is pinned offline (UV_OFFLINE, UV_NO_INDEX, UV_FIND_LINKS=<this dataset>, UV_PYTHON_DOWNLOADS=never).
     bench_heldout then runs unchanged with base /content/py312/bin/python, exactly as on Colab.
  5. The engine identity from setup_install.py is asserted against /content/py312.
prepare_and_smoke() then builds every task env and, inside a sandbox venv made the way swegemma 0.2.11 makes one,
runs pytest collection. It fails before vLLM starts if any import, plugin or path is foreign.
"""
import glob
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile

STARTER_ENV = {'LITELLM_LOCAL_MODEL_COST_MAP': 'True', 'TRANSFORMERS_NO_TF': '1', 'VLLM_WORKER_MULTIPROC_METHOD': 'spawn',
               'VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS': '1', 'VLLM_ENGINE_READY_TIMEOUT_S': '1200',
               'VLLM_NO_USAGE_STATS': '1', 'OTEL_SDK_DISABLED': 'true',
               'PYTORCH_CUDA_ALLOC_CONF': 'expandable_segments:True'}
OFFLINE_ENV = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_DATASETS_OFFLINE': '1',
               'DO_NOT_TRACK': '1', 'UV_OFFLINE': '1', 'UV_NO_INDEX': '1', 'UV_PYTHON_DOWNLOADS': 'never',
               'UV_NO_PROGRESS': '1'}
TOOLS = ('uv==0.12.7', 'py-spy==0.4.1')
FARM_EXTRAS = ('pytest-timeout==2.4.0',)  # in Colab's /content/py312, absent from the Kaggle image
STANDALONE = 'cpython-3.12.13-x86_64-linux-gnu.tar.gz.bin'
CLOSURE = 'harness-closure.json'
# setup_install.py's identity assertion, verbatim values (Colab and Kaggle run the same engine).
EXPECTED_PACKAGES = {'vllm': '0.19.1', 'torch': '2.10.0+cu128', 'swegemma': '0.2.11', 'adk-submission': '0.2.13',
                     'adk-eval-core': '0.1.0', 'google-adk': '1.36.1', 'litellm': '1.82.4', 'transformers': '5.13.1'}
EXPECTED_SOURCES = {
    'vllm/model_executor/models/gemma4.py': '31c752290ca93c2d004b61e14f9bf7e6de2f11e59b538a903b3b409c9b96b5c5',
    'vllm/tool_parsers/gemma4_tool_parser.py': '682b2152b76c031df9c58c3ffbb5b243945be5d8957ebdce00faef1b9de6b889',
    'swegemma/tools/base.py': '535a0e6d121549b41906685d0e440e8709c4b8b434bc31dcc82fa7740ec66281'}
IDENTITY_PROBE = ("import hashlib,importlib.metadata as m,json;from pathlib import Path;"
                  "root=Path(m.distribution('vllm').locate_file(''));"
                  "print(json.dumps({'packages':{p:m.version(p) for p in %r},"
                  "'sources':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in %r},"
                  "'vllm_site':str(root)}))")


def normalize(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def offline_environment(wheel_dir):
    return {**STARTER_ENV, **OFFLINE_ENV, 'UV_FIND_LINKS': str(wheel_dir)}


def starter_wheel_names(wheelhouse_dir):
    """The starter's mapping: Kaggle strips '+' from uploaded names, so '...cu128...' becomes '...+cu128...'."""
    names = {}
    for wheel in sorted(Path(wheelhouse_dir).rglob('*.whl')):
        if 'cutlass' in wheel.name.lower():
            continue
        names[wheel] = wheel.name.replace('cu128', '+cu128') if ('cu128' in wheel.name and '+' not in wheel.name) \
            else wheel.name
    return names


def run(command, log=print, env=None):
    log('RUN ' + ' '.join(map(str, command[:8])) + (' ...' if len(command) > 8 else ''))
    subprocess.run(list(map(str, command)), check=True, env=env)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


# ------------------------------------------------------------------------------------------------ standalone CPython
def extract_standalone(archive, target, expected_sha256):
    """Unpack python-build-standalone (top directory 'python/') to target; return target/bin/python3.12."""
    if sha256(archive) != expected_sha256:
        raise ValueError('Standalone CPython archive changed')
    target = Path(target)
    if target.exists():
        raise FileExistsError(target)
    scratch = target.parent / (target.name + '.extract')
    with tarfile.open(archive, 'r:gz') as tar:
        tar.extractall(scratch, filter='data')
    (scratch / 'python').rename(target)
    scratch.rmdir()
    interpreter = target / 'bin' / 'python3.12'
    if not interpreter.is_file():
        raise RuntimeError(f'No python3.12 in {archive}')
    return interpreter


# ------------------------------------------------------------------------------------------------ harness farm
def _distribution_files(dist):
    """Paths (relative to the distribution's site directory) the distribution owns, from RECORD."""
    files = dist.files
    if files is None:
        raise RuntimeError(f'{dist.metadata["Name"]} has no RECORD; cannot link it exactly')
    out = set()
    for f in files:
        parts = PurePosixPath(str(f).replace('\\', '/')).parts
        if parts and parts[0] not in ('..', '/') and not str(f).startswith('/'):
            out.add(parts)
    return out


def build_harness_farm(target_site, names, search_paths, log=print):
    """Symlink exactly the distributions in `names` (first match along search_paths) into target_site.

    A path is linked whole when everything under it belongs to harness distributions in one site directory;
    otherwise a real directory is made and its children are considered one level down (namespace packages such as
    google/ or nvidia/ shared with non-harness distributions). Returns {'linked': {name: version}, 'missing': [...]}.
    """
    target_site = Path(target_site)
    wanted = {normalize(n) for n in names}
    chosen, entries = {}, []
    for dist in importlib.metadata.distributions(path=[str(p) for p in search_paths]):
        name = normalize(dist.metadata['Name'] or '')
        site = Path(dist.locate_file(''))
        harness = name in wanted and name not in chosen
        if harness:
            chosen[name] = dist
        try:
            files = _distribution_files(dist)
        except RuntimeError:
            if harness:
                raise
            continue  # a foreign distribution without RECORD: its files stay unlinked unless shared
        entries += [(site, parts, harness) for parts in files]

    def place(prefix, items):
        groups = {}
        for site, parts, harness in items:
            if len(parts) > len(prefix):
                groups.setdefault(parts[len(prefix)], []).append((site, parts, harness))
        for component, group in sorted(groups.items()):
            mine = [g for g in group if g[2]]
            if not mine:
                continue
            path = prefix + (component,)
            sites = {g[0] for g in group}
            leaf = any(len(g[1]) == len(path) for g in mine)
            destination = target_site.joinpath(*path)
            if leaf or (all(g[2] for g in group) and len(sites) == 1):
                source = mine[0][0].joinpath(*path)
                if source.exists() and not destination.exists() and not destination.is_symlink():
                    destination.symlink_to(source)
            else:
                destination.mkdir(exist_ok=True)
                place(path, group)

    target_site.mkdir(parents=True, exist_ok=True)
    place((), entries)
    linked = {name: dist.version for name, dist in chosen.items()}
    missing = sorted(wanted - set(chosen))
    log(f'HARNESS_FARM linked {len(linked)} distributions; not in the image: {missing}')
    return {'linked': linked, 'missing': missing}


def image_site_dirs(python, env):
    paths = json.loads(subprocess.check_output([str(python), '-c', 'import json,sys;print(json.dumps(sys.path))'],
                                               text=True, env=env))
    return [p for p in paths if p.rstrip('/').endswith(('site-packages', 'dist-packages')) and Path(p).is_dir()]


# ------------------------------------------------------------------------------------------------ setup
def setup(wheelhouse_dir, wheel_dir, working_dir, content=Path('/content'), python=sys.executable, log=print,
          staging=Path('/tmp/wheelhouse')):
    """Install the offline runtime; return the bench interpreter (/content/py312/bin/python)."""
    wheel_dir, working_dir, content = Path(wheel_dir), Path(working_dir), Path(content)
    manifest = json.loads((wheel_dir / 'wheels-manifest.json').read_text())
    for name, meta in manifest['files'].items():
        if (wheel_dir / name).stat().st_size != meta['size']:
            raise ValueError(f'Offline file changed: {name}')
    os.environ.update(offline_environment(wheel_dir))
    clean = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    for pattern in ('/usr/local/lib/python*/dist-packages/*cutlass*.pth', '/usr/local/lib/python*/site-packages/*cutlass*.pth'):
        for pth in glob.glob(pattern):
            os.unlink(pth)
    staging = Path(staging)
    staging.mkdir(parents=True, exist_ok=True)
    for source, name in starter_wheel_names(wheelhouse_dir).items():
        if not (staging / name).exists():
            os.symlink(source, staging / name)
    wheels = sorted(str(w) for w in staging.glob('*.whl'))
    if not wheels:
        raise RuntimeError('Competition wheelhouse is empty or not attached')
    log(f'{len(wheels)} competition wheels')
    run([python, '-m', 'pip', 'install', '-q', '--no-index', '--no-deps', '--force-reinstall', *wheels], log)
    run([python, '-m', 'pip', 'install', '-q', '--no-index', '--no-deps', '--find-links', wheel_dir, *TOOLS], log)
    bindir = Path(python).parent
    uv, spy = shutil.which('uv') or str(bindir / 'uv'), shutil.which('py-spy') or str(bindir / 'py-spy')
    for tool in (uv, spy):
        if not Path(tool).is_file():
            raise RuntimeError(f'{tool} missing after offline install')

    root = extract_standalone(wheel_dir / STANDALONE, content / 'cpython', manifest['standalone']['sha256'])
    venv = content / 'py312'
    run([uv, 'venv', '-q', '--python', root, venv], log, env=clean)
    bench_python = venv / 'bin' / 'python'
    site = next(venv.glob('lib/python3.12/site-packages'))
    closure = json.loads((wheel_dir / CLOSURE).read_text())
    farm = build_harness_farm(site, closure['names'], image_site_dirs(python, clean), log)
    run([uv, 'pip', 'install', '-q', '--offline', '--no-index', '--find-links', wheel_dir, '--python', bench_python,
         '--no-deps', *FARM_EXTRAS], log, env=clean)
    for tool in (spy, uv):
        (venv / 'bin' / Path(tool).name).symlink_to(tool)

    working_dir.mkdir(parents=True, exist_ok=True)
    freeze = subprocess.run([uv, 'pip', 'freeze', '--python', str(bench_python)], capture_output=True, text=True,
                            env=clean)
    (working_dir / 'pip_freeze.txt').write_text(freeze.stdout)
    run([bench_python, '-c', 'import google.auth, google.genai, google.adk, swegemma.evaluate, adk_submission, '
                             'vllm, vllm.entrypoints.openai.api_server, litellm, yaml, pytest'], log, env=clean)
    identity = json.loads(subprocess.check_output(
        [str(bench_python), '-c', IDENTITY_PROBE % (list(EXPECTED_PACKAGES), list(EXPECTED_SOURCES))],
        text=True, env=clean))
    identity['uv'] = subprocess.run([uv, '--version'], capture_output=True, text=True).stdout.strip()
    identity['python'] = subprocess.check_output([str(bench_python), '-c', 'import sys;print(sys.version)'],
                                                 text=True).strip()
    identity['farm'] = farm
    (working_dir / 'runtime-identity.json').write_text(json.dumps(identity, indent=2))
    if identity['packages'] != EXPECTED_PACKAGES:
        raise RuntimeError(f"Engine package drift: {identity['packages']}")
    if identity['sources'] != EXPECTED_SOURCES:
        raise RuntimeError(f"Captured runtime source drift: {identity['sources']}")
    if Path(identity['vllm_site']) != site:
        raise RuntimeError(f"vllm resolved outside the harness farm: {identity['vllm_site']}")
    log('Pinned scorer packages and sources matched; harness-only runtime ready.')
    return str(bench_python)


# ------------------------------------------------------------------------------------------------ pre-vLLM smoke
SMOKE_IMPORTS = ('vllm', 'swegemma.evaluate', 'adk_submission', 'google.adk', 'litellm', 'torch', 'yaml', 'pytest')
PREPARE = """import json,sys
code,data,config,work,out=sys.argv[1:6]
sys.path.insert(0,code)
import bench_heldout
routes=bench_heldout.prepare_environments(data,json.load(open(config)),work,sys.executable)
open(out,'w').write(json.dumps({'routes':routes,'base_sites':bench_heldout.site_packages(sys.executable)},indent=2))
"""
# Run by each task env's interpreter. It (1) imports the engine and reads its versions, then (2) builds a sandbox
# venv the way swegemma 0.2.11 SubprocessManager.start() does (venv.create with system_site_packages=True, pip if
# ensurepip exists, and _host_env.pth listing this interpreter's 'site-packages' sys.path entries). Inside that
# sandbox it (3) runs pytest collection on a one-test file and (4) lists pytest11 plugins and sys.path.
ENV_PROBE = r'''
import importlib.metadata as m, json, os, shutil, subprocess, sys, tempfile, venv
from pathlib import Path
packages, imports = json.loads(sys.argv[1]), json.loads(sys.argv[2])
out = {'versions': {p: m.version(p) for p in packages}}
for name in imports:
    __import__(name)
root = Path(tempfile.mkdtemp(prefix='env-smoke-'))
try:
    env_dir, ws = root / 'venv', root / 'workspace'
    ws.mkdir()
    try:
        venv.create(env_dir, system_site_packages=True, with_pip=True, symlinks=True, clear=True)
        out['sandbox_pip'] = True
    except Exception:
        venv.create(env_dir, system_site_packages=True, with_pip=False, symlinks=True, clear=True)
        out['sandbox_pip'] = False
    host = [p for p in sys.path if 'site-packages' in p and Path(p).is_dir()]
    for sp in env_dir.glob('lib/python*/site-packages'):
        (sp / '_host_env.pth').write_text('\n'.join(host) + '\n', encoding='utf-8')
    (ws / 'test_env_smoke.py').write_text('def test_ok():\n    assert True\n')
    py = str(env_dir / 'bin' / 'python3')
    clean = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    clean['PYTHONPATH'] = str(ws)
    co = subprocess.run([py, '-m', 'pytest', '--co', '-q', '-p', 'no:cacheprovider', 'test_env_smoke.py'],
                        cwd=ws, capture_output=True, text=True, timeout=300, env=clean)
    out['collect'] = {'returncode': co.returncode, 'tail': (co.stdout + co.stderr)[-1500:]}
    listing = ('import importlib.metadata as m,json,sys;'
               'print(json.dumps({"pytest11":[[e.name,e.dist.metadata["Name"],str(e.dist.locate_file(""))]'
               ' for e in m.entry_points(group="pytest11")],"sys_path":sys.path}))')
    pl = subprocess.run([py, '-c', listing], cwd=ws, capture_output=True, text=True, timeout=120, env=clean)
    out['sandbox'] = json.loads(pl.stdout) if pl.returncode == 0 else {'error': pl.stderr[-1500:]}
finally:
    shutil.rmtree(root, ignore_errors=True)
print(json.dumps(out))
'''


def judge(row, expected, forbidden):
    """True when the env imports the engine and its sandbox collects with no foreign plugin or path."""
    problems = []
    if row.get('returncode') != 0:
        problems.append('probe failed')
    if 'Error in sitecustomize' in row.get('stderr_tail', ''):
        problems.append('sitecustomize error')
    if row.get('versions') != expected:
        problems.append('engine versions differ')
    collect = row.get('collect') or {}
    if collect.get('returncode') != 0 or '1 test collected' not in collect.get('tail', ''):
        problems.append('pytest collection failed')
    sandbox = row.get('sandbox') or {}
    if 'error' in sandbox or 'sys_path' not in sandbox:
        problems.append('sandbox listing failed')
    for path in sandbox.get('sys_path', []):
        if any(path.startswith(f) for f in forbidden):
            problems.append(f'foreign path on sandbox sys.path: {path}')
    for name, dist, location in sandbox.get('pytest11', []):
        if any(location.startswith(f) for f in forbidden):
            problems.append(f'foreign pytest plugin {name} ({dist}) from {location}')
    return problems


def prepare_and_smoke(python, code_dir, data_dir, config_path, work, report_path, expected=None,
                      imports=SMOKE_IMPORTS, forbidden=None, workers=16, timeout=900, log=print):
    """Build the task envs exactly as bench_main_gemma.py will (same interpreter, code and config; it then reuses
    them through their heldout-ready.json bindings), then probe every env (ENV_PROBE). Raises on any problem.

    `forbidden`: path prefixes no sandbox may see (default: the image's dist-packages directories).
    """
    from concurrent.futures import ThreadPoolExecutor
    expected = EXPECTED_PACKAGES if expected is None else expected
    forbidden = ['/usr/local/lib/python3', '/usr/lib/python3'] if forbidden is None else list(forbidden)
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}  # as the kernels launch run_bench.py
    prepared = Path(str(report_path) + '.prepare.json')
    r = subprocess.run([str(python), '-c', PREPARE, str(code_dir), str(data_dir), str(config_path), str(work),
                        str(prepared)], env=env, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'prepare_environments failed: {r.stdout[-1500:]} {r.stderr[-1500:]}')
    state = json.loads(prepared.read_text())
    if not state['base_sites']:
        raise RuntimeError('Base interpreter exposes no site-packages to the task envs')
    args = [json.dumps(list(expected)), json.dumps(list(imports))]

    def smoke(interpreter):
        try:
            p = subprocess.run([interpreter, '-c', ENV_PROBE, *args], env=env, capture_output=True, text=True,
                               timeout=timeout)
        except subprocess.TimeoutExpired:
            return {'python': interpreter, 'problems': ['timeout']}
        row = {'python': interpreter, 'returncode': p.returncode, 'stderr_tail': p.stderr[-1500:]}
        try:
            row.update(json.loads(p.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            pass
        row['problems'] = judge(row, expected, forbidden)
        return row

    interpreters = sorted({route['python'] for route in state['routes'].values()})
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(smoke, interpreters))
    failed = [r for r in rows if r['problems']]
    plugins = sorted({p[0] for r in rows for p in (r.get('sandbox') or {}).get('pytest11', [])})
    report = {'base_sites': state['base_sites'], 'routes': len(state['routes']), 'interpreters': len(rows),
              'pytest11_seen': plugins, 'failed': failed, 'expected': expected, 'imports': list(imports),
              'forbidden': forbidden, 'sample': rows[:2]}
    Path(report_path).write_text(json.dumps(report, indent=2, default=str))
    log(f'ENV_SMOKE {len(rows) - len(failed)}/{len(rows)} envs pass; base_sites {state["base_sites"]}; '
        f'pytest11 {plugins}')
    if failed:
        raise RuntimeError(f'{len(failed)} task envs failed the smoke, e.g. {failed[0]["python"]}: '
                           f'{failed[0]["problems"][:5]}')
    return report
