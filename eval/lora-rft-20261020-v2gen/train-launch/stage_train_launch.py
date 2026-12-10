"""Stage the private Kaggle launch dataset, results seed and paste-in boot cell for the RFT training run (CPU only).

    python eval/lora-rft-20261016/train-launch/stage_train_launch.py

Writes (all under eval/lora-rft-20261016/train-launch/):
  dataset/       flat launch dataset: train/val jsonl, train_qlora.py (byte copy of dev/lora), setup_install.py and
                 kaggle_image_overrides.txt (byte copies of the generation launch, checked against dataset-v2's
                 members.json), src/* (launch.py with the members hash filled in), train_config.json, members.json,
                 dataset-metadata.json (private)
  results-seed/  dataset-metadata.json (private) + README.md: creates the empty results dataset before the run
  boot_train.py  the one Colab cell; pins launch.py's sha256
Nothing is uploaded.
"""
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = HERE / 'src'
OUT = HERE / 'dataset'
SEED = HERE / 'results-seed'
BOOT = HERE / 'boot_train.py'
LAUNCH_DATASET = 'raydestar/gemma-lora-rft-train-v2-20261021'
RESULTS_DATASET = 'raydestar/gemma-lora-rft-adapters-v2-20261021'
TRAIN_SET = HERE.parent / 'train-set'
GEN_STAGE = ROOT / 'eval/lora-rft-20261016/dataset-v2'  # the published generation launch (raydestar/gemma-lora-rft-20261016)
COPIES = {
    'train.jsonl': TRAIN_SET / 'train.jsonl',
    'val.jsonl': TRAIN_SET / 'val.jsonl',
    'train_qlora.py': ROOT / 'dev' / 'lora' / 'train_qlora.py',
    'setup_install.py': GEN_STAGE / 'setup_install.py',
    'kaggle_image_overrides.txt': GEN_STAGE / 'kaggle_image_overrides.txt',
    'adapter_check.py': SRC / 'adapter_check.py',
    'on_epoch.py': SRC / 'on_epoch.py',
    'probe_adapter.py': SRC / 'probe_adapter.py',
    'kdl.py': SRC / 'kdl.py',
    'train_config.json': SRC / 'train_config.json',
}

BOOT_TEMPLATE = '''# LoRA RFT training (w4a16 base, r32/a64, 2 epochs) + adapter serving probe. One cell; run once on an 80 GB GPU
# runtime (H100 80GB or A100 80GB; smaller GPUs are refused before anything is downloaded). Needs the Colab secret
# KAGGLE_API_TOKEN with notebook access. Results: private dataset {results}. Estimated A100 ~11 h (~75 units).
import hashlib,os,subprocess,sys
from pathlib import Path
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN']=userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable,'-m','pip','install','-q','kaggle'],check=True)
subprocess.run(['kaggle','datasets','download','{launch}','-f','launch.py','-p','/content','-q','--force'],check=True)
source=Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest()=='{digest}','Launch changed; stop before spending GPU time.'
exec(compile(source,'/content/launch.py','exec'))
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_inputs():
    gen_members = json.loads((GEN_STAGE / 'members.json').read_text())
    for name in ('setup_install.py', 'kaggle_image_overrides.txt'):
        assert sha(GEN_STAGE / name) == gen_members[name], f'{name} differs from the generation launch'
    report = json.loads((TRAIN_SET / 'build_report.json').read_text())
    cfg = json.loads((SRC / 'train_config.json').read_text())
    counts = {s: sum(1 for _ in open(TRAIN_SET / f'{s}.jsonl', encoding='utf-8')) for s in ('train', 'val')}
    assert counts == {'train': report['train_rows'], 'val': report['val_rows']} == \
        {'train': cfg['expect']['train_rows'], 'val': cfg['expect']['val_rows']}, counts
    assert report['max_len'] == cfg['trainer_args']['max_len']


def stage():
    check_inputs()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, src in COPIES.items():
        shutil.copy2(src, OUT / name)
    members = {name: sha(OUT / name) for name in sorted(COPIES)}
    (OUT / 'members.json').write_text(json.dumps(members, indent=2) + '\n')
    text = (SRC / 'launch.py').read_text(encoding='utf-8')
    for old, new in (("'__LAUNCH_DATASET__'", repr(LAUNCH_DATASET)),
                     ("'__MEMBERS_SHA256__'", repr(sha(OUT / 'members.json')))):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    assert f"RESULTS_DATASET = {RESULTS_DATASET!r}" in text
    (OUT / 'launch.py').write_bytes(text.encode('utf-8'))
    meta = {'title': 'Gemma LoRA RFT train v2 20261021', 'id': LAUNCH_DATASET, 'isPrivate': True,
            'licenses': [{'name': 'other'}]}
    (OUT / 'dataset-metadata.json').write_text(json.dumps(meta, indent=2) + '\n')
    if SEED.exists():
        shutil.rmtree(SEED)
    SEED.mkdir()
    (SEED / 'dataset-metadata.json').write_text(json.dumps(
        {'title': RESULTS_DATASET.split('/')[1], 'id': RESULTS_DATASET, 'isPrivate': True,
         'licenses': [{'name': 'other'}]}, indent=2) + '\n')
    (SEED / 'README.md').write_text('RFT LoRA adapters (w4a16 base, rank 32) per epoch, train log and serving probe, '
                                    'written by eval/lora-rft-20261016/train-launch. Private.\n')
    BOOT.write_text(BOOT_TEMPLATE.format(launch=LAUNCH_DATASET, results=RESULTS_DATASET,
                                         digest=sha(OUT / 'launch.py')), encoding='utf-8')
    size = sum(p.stat().st_size for p in OUT.iterdir())
    print(json.dumps({'dataset': str(OUT), 'files': len(list(OUT.iterdir())), 'bytes': size,
                      'launch_sha256': sha(OUT / 'launch.py'), 'members_sha256': sha(OUT / 'members.json'),
                      'boot': str(BOOT)}, indent=1))


if __name__ == '__main__':
    stage()
