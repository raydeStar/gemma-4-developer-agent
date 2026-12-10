"""Bind the development launch to the already frozen files and probe runtime."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAGE = ROOT / 'dataset'
plan = json.loads((ROOT / 'lora-v9-plan.json').read_text())
probe = json.loads((ROOT.parent.parent / 'colab-bench/lora-probe2-20261012/runtime-identity.json').read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
for name, expected in plan['code_member_sha256'].items():
    assert sha(STAGE / name) == expected, name
admission = {
    'code_member_sha256': plan['code_member_sha256'],
    'runtime_file_sha256': {p: h for p, h in probe['files'].items()
                            if p.startswith('/tmp/wheelhouse/') or '/models/' in p},
    'package_versions': probe['packages'],
    'frozen_plan_sha256': sha(ROOT / 'lora-v9-plan.json'),
}
dest = STAGE / 'launch-admission.json'
admission_text = json.dumps(admission, indent=2) + '\n'
if dest.exists():
    assert dest.read_text() == admission_text, 'Preserve the existing admission envelope.'
else:
    dest.write_text(admission_text)
wrapper = '''# Authorized v9 development comparison; one blocking cell, no automatic retry.
import hashlib, json, os, subprocess, sys
from pathlib import Path
from google.colab import userdata
for key in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        value = userdata.get(key)
        if value:
            os.environ[key] = value
    except Exception:
        pass
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle'], check=True)
launch_dir = Path('/content/handoff-v9')
launch_dir.mkdir(exist_ok=True)
for name, expected in BOOT_HASHES.items():
    subprocess.run(['kaggle', 'datasets', 'download', 'raydestar/gemma-handoff-20261012',
                    '-f', name, '-p', str(launch_dir), '-q'], check=True)
    assert hashlib.sha256((launch_dir / name).read_bytes()).hexdigest() == expected, name
admission = json.loads((launch_dir / 'launch-admission.json').read_text())
source = (launch_dir / 'colab_rerun.ipy').read_text()
first, remaining = source.split('if CONFIG_OVERRIDE:', 1)
setup, run = ('if CONFIG_OVERRIDE:' + remaining).split('# Run the unchanged Kaggle bench as a child process, then upload.', 1)
def checked_cell(code):
    result = get_ipython().run_cell(code)
    if result.error_before_exec or result.error_in_exec:
        raise RuntimeError('Launch stopped; preserve this infrastructure outcome.')
checked_cell(first)
for name, expected in admission['code_member_sha256'].items():
    if name == 'dataset-metadata.json':
        continue  # Kaggle consumes this upload descriptor; it is not a dataset member.
    path = K / 'datasets' / BENCH_DATASET / name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, name
print('Frozen code and candidate bundle hashes match. The butler has checked the seals.', flush=True)
checked_cell(setup)
runtime_actual = {}
for name, expected in admission['runtime_file_sha256'].items():
    path = Path(name)
    runtime_actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert runtime_actual[name] == expected, 'Runtime drift: ' + name
identity = json.loads(subprocess.check_output([PY, '-c',
    "import sys,json,importlib.metadata as m; print(json.dumps({'python':sys.version, 'packages':{p:m.version(p) for p in "
    + repr(list(admission['package_versions'])) + "}}))"], text=True,
    env={k:v for k,v in os.environ.items() if k != 'PYTHONPATH'}))
assert identity['packages'] == admission['package_versions'], identity
identity.update({'files': runtime_actual, 'frozen_plan_sha256': admission['frozen_plan_sha256'],
                 'code_member_sha256': admission['code_member_sha256']})
Path('/content/working/runtime-admission.json').write_text(json.dumps(identity, indent=2))
print('Runtime admission passed; starting the single 64-run development study.', flush=True)
upload_files = "for f in ('/content/working/pip_freeze.txt', '/content/bench.log'):"
assert run.count(upload_files) == 1
run = run.replace(upload_files, "for f in ('/content/working/pip_freeze.txt', '/content/bench.log', '/content/working/runtime-admission.json'):")
checked_cell(run)
'''
wrapper = 'BOOT_HASHES = ' + repr({n: sha(STAGE / n) for n in ('colab_rerun.ipy', 'launch-admission.json')}) + '\n' + wrapper
ast.parse(wrapper)
(ROOT / 'launch-cell.py').write_text(wrapper)
print(json.dumps({'boot_hashes': {n: sha(STAGE / n) for n in ('colab_rerun.ipy', 'launch-admission.json')},
                  'runtime_files': len(admission['runtime_file_sha256']),
                  'code_files': len(admission['code_member_sha256'])}, indent=2))
