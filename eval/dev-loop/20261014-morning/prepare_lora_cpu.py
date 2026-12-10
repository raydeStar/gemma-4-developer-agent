"""Package the admitted CPU inputs and tested runners; does not upload or launch."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
DAY = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'dev/lora'))
from onpolicy_environments import inspect_pool


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    inputs = DAY / 'lora-inputs'
    manifest, _ = inspect_pool(inputs)
    assert manifest['qualified_tasks'] == 202 and manifest['learner'] is None
    expected = json.loads((DAY / 'lora-cpu-runtime-expected.json').read_text())
    assert expected['packages'] == {'swegemma': '0.2.11', 'adk-submission': '0.2.13', 'adk-eval-core': '0.1.0',
                                    'google-adk': '1.36.1', 'litellm': '1.82.4', 'transformers': '5.13.1'}
    out = DAY / 'lora-cpu-dataset'; out.mkdir(exist_ok=False)
    with tarfile.open(out / 'inputs.tar', 'w') as archive:
        for path in sorted(inputs.iterdir()):
            archive.add(path, arcname=path.name)
    paths = ['dev/lora/onpolicy_environments.py', 'dev/lora/onpolicy_remote_controls.py',
             'dev/lora/onpolicy_campaign.py', 'dev/lora/heldout_exclusions.py',
             'dev/kaggle-bench/dataset/bench_heldout.py', 'eval/heldout/workspace_sitecustomize.py']
    with tarfile.open(out / 'code.tar', 'w') as archive:
        for name in paths:
            archive.add(ROOT / name, arcname=name)
        for path in sorted((inputs / 'workspace-metadata').rglob('*')):
            if path.is_file():
                archive.add(path, arcname=path.relative_to(inputs / 'workspace-metadata').as_posix())
    shutil.copy2(DAY / 'lora_cpu_launch.py', out / 'lora_cpu_launch.py')
    shutil.copy2(DAY / 'lora_cpu_runtime_probe.py', out / 'runtime_probe.py')
    shutil.copy2(DAY / 'lora-cpu-runtime-expected.json', out / 'runtime-expected.json')
    wheels = [ROOT / 'official/hosted-wheels-latest/swegemma-0.2.11-py3-none-any.whl',
              ROOT / 'official/hosted-wheels-0.2.13/adk_submission-0.2.13-py3-none-any.whl']
    (out / 'official-wheel-hashes.json').write_text(json.dumps({p.name: sha(p) for p in wheels}, indent=2))
    (out / 'members.json').write_text(json.dumps({p.name: sha(p) for p in out.iterdir() if p.is_file()}, indent=2))
    (out / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma LoRA CPU 20261014',
        'id': 'raydestar/gemma-lora-cpu-20261014', 'isPrivate': True, 'licenses': [{'name': 'other'}]}, indent=2))
    boot = '''# Run once in a separate CPU Colab runtime. No inference or training.
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','raydestar/gemma-lora-cpu-20261014','-f','lora_cpu_launch.py','-p','/content','-q'],check=True)
source=Path('/content/lora_cpu_launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='__SHA__','CPU launch bytes changed'
exec(compile(source,'/content/lora_cpu_launch.py','exec'))
'''
    (DAY / 'lora_cpu_boot.py').write_text(boot.replace('__SHA__', sha(out / 'lora_cpu_launch.py')))
    evidence = DAY / 'lora-cpu-evidence-seed'; evidence.mkdir(exist_ok=False)
    (evidence / 'dataset-metadata.json').write_text(json.dumps({'title': 'Gemma LoRA CPU evidence 20261014',
        'id': 'raydestar/gemma-lora-cpu-evidence-20261014', 'isPrivate': True, 'licenses': [{'name': 'other'}]}, indent=2))
    (evidence / 'README.txt').write_text('Destination for the separately bounded 202-task CPU control run. Not yet launched. No inference or training.\n')
    print(json.dumps({'tasks': 202, 'files': len(list(out.iterdir())),
                      'bytes': sum(p.stat().st_size for p in out.iterdir()), 'uploaded': False, 'model_calls': 0}))
    print('CPU instruments packed; the A100 keeps its own appointment.')


if __name__ == '__main__':
    main()
