"""Write dev/colab/gemma_lora_train.ipynb: a Colab notebook that trains the LoRA pilot with dev/lora/train_qlora.py.

    python dev/colab/make_train_notebook.py

Data in and adapters out go through private Kaggle datasets (the owner's Google Drive is nearly full, and browser
uploads are capped at 10 MB): the agent publishes `raydestar/gemma-lora-data` (train_qlora.py + gzipped rendered data,
staged in dev/colab/kaggle_data/), and the notebook writes the trained adapters to `raydestar/gemma-lora-adapters`.

Owner steps before running it in Colab:
  1. Runtime > Change runtime type > A100 GPU (Colab Pro gave an A100-SXM4-80GB on 2026-10-10).
  2. Colab Secrets (key icon, left sidebar): add KAGGLE_API_TOKEN, or KAGGLE_USERNAME + KAGGLE_KEY (kaggle.json from
     kaggle.com/settings > API > Create New Token), and switch
     on "Notebook access" for both. Optional HF_TOKEN (the model repo is public and not gated).
Cost: sft_v8 (banded attention, max-len 16384) ~2 A100 h per epoch (~14 units/epoch; 2 epochs ~30 units) + ~15 min of
downloads. The training cell blocks until the end: Colab idle-kills runtimes with no running cell (2026-10-10).
"""

import json
from pathlib import Path

BASE = "google/gemma-4-31B-it-qat-q4_0-unquantized"  # the bf16 QAT weights the served W4A16 model was made from

CELLS = [
    ("markdown", f"""# Gemma 4 31B LoRA pilot (QLoRA SFT on agent trajectories)

Trains a LoRA (rank 64, 2 epochs, a checkpoint per epoch) on `{BASE}`: the half-precision QAT checkpoint behind
the competition's `gemma-4-31b-it-qat-w4a16-ct`. Data comes from the private Kaggle dataset `raydestar/gemma-lora-data`;
adapters go to `raydestar/gemma-lora-adapters`. Needs: A100 runtime, Colab secrets KAGGLE_USERNAME and KAGGLE_KEY."""),
    ("code", "!nvidia-smi --query-gpu=name,memory.total --format=csv"),
    ("code", "!pip install -q 'transformers>=5.13' 'peft>=0.21' 'accelerate>=1.15' bitsandbytes safetensors hf_transfer kaggle"),
    ("code", """import os, glob, gzip
from google.colab import userdata
def secret(name):
    try:
        return userdata.get(name)
    except Exception:
        return None
# Either a Kaggle API token (KAGGLE_API_TOKEN) or the kaggle.json pair (KAGGLE_USERNAME + KAGGLE_KEY).
for k in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    if secret(k):
        os.environ[k] = secret(k)
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'add Kaggle credentials in Colab Secrets'
try:
    os.environ['HF_TOKEN'] = userdata.get('HF_TOKEN')  # optional
except Exception:
    pass
os.environ['HF_HUB_ENABLE_HF_TRANSFER'] = '1'
DATA = 'sft_v9'  # sft_v8b's examples with thought tokens out of the loss (render_sft.py --no-thought-loss, 2026-10-11)
import subprocess, zipfile
# One file at a time (a new dataset's whole-archive download can 404 for a while); Kaggle stores our .gz uploads
# decompressed and may serve a large single file as <name>.zip.
for f in ('train_qlora.py', 'upload_adapter.py', f'rendered_{DATA}_train.jsonl', f'rendered_{DATA}_val.jsonl'):
    r = subprocess.run(['kaggle', 'datasets', 'download', 'raydestar/gemma-lora-data', '-f', f, '-p', '/content', '-q'],
                       capture_output=True, text=True)
    if os.path.exists(f'/content/{f}.zip'):
        zipfile.ZipFile(f'/content/{f}.zip').extractall('/content')
    assert os.path.exists(f'/content/{f}'), (f, r.stdout[-500:], r.stderr[-500:])
for split in ('train', 'val'):
    name = f'/content/rendered_{DATA}_{split}.jsonl'
    print(name, sum(1 for _ in open(name)), 'examples')"""),
    ("code", f"""from huggingface_hub import snapshot_download
# ~62 GB of bf16 weights; only the files transformers needs.
path = snapshot_download('{BASE}', local_dir='/content/model',
                         allow_patterns=['*.json', '*.safetensors', '*.jinja', 'tokenizer*'])
print(path)"""),
    ("code", """# Blocking on purpose: Colab idle-kills a runtime whose notebook runs no cell, even on Pro+, and a nohup'd trainer
# does not count (the 2026-10-10 pilot lost epoch 2 that way). Keep this cell running until training ends.
!cd /content && PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python train_qlora.py --model /content/model \
    --train rendered_{DATA}_train.jsonl --val rendered_{DATA}_val.jsonl \
    --out /content/adapter_{DATA} --rank 64 --alpha 64 --lr 1e-4 --epochs 2 --grad-accum 8 --max-len 16384 \
    --on-epoch "python /content/upload_adapter.py {{dir}} {{epoch}} {DATA}" 2>&1 | tee /content/train.log
# Each epoch's checkpoint is uploaded to raydestar/gemma-lora-adapters as soon as it is saved."""),
    ("code", """!tail -c 2000 /content/adapter_{DATA}/train_log.json
!kaggle datasets files raydestar/gemma-lora-adapters"""),
    ("markdown", """Fallback if the Kaggle upload fails: zip the adapter and download it through the browser:
`!cd /content && zip -r adapter.zip adapter_sft_v4` then `from google.colab import files; files.download('/content/adapter.zip')`.
**Then disconnect the runtime (Runtime > Disconnect and delete runtime) so it stops using compute units.**"""),
]


def main():
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"accelerator": "GPU", "colab": {"gpuType": "A100", "machine_shape": "hm"},
                       "kernelspec": {"name": "python3", "display_name": "Python 3"}},
          "cells": []}
    for kind, src in CELLS:
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
        if kind == "code":
            cell.update(outputs=[], execution_count=None)
        nb["cells"].append(cell)
    out = Path(__file__).with_name("gemma_lora_train.ipynb")
    out.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
