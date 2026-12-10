BOOT_HASHES = {'colab_rerun.ipy': 'd53b4c4ab11e55ea5c24e0de4fa3e8ac7bdb1c05d4b7404f199a666fdb999820', 'launch-admission.json': '9119cf1fff8affb27f5a85fd903d21632396d72b9dea85ceb2da84e0fa66869b'}
# Authorized v9 development comparison; one blocking cell, no automatic retry.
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
