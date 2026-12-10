"""Upload one epoch checkpoint of the LoRA pilot to the private Kaggle dataset raydestar/gemma-lora-adapters.

    python upload_adapter.py <epoch dir> <epoch> [data tag]
Called by train_qlora.py --on-epoch after each epoch. Files accumulate in /content/upload (each Kaggle version holds
every checkpoint so far) as flat files "<tag>_r64_e<N>__adapter_config.json" / "__adapter_model.safetensors", the
format the GPU bench's "adapter_sources" option reads.
"""

import json
import os
import shutil
import subprocess
import sys
import time

src, epoch = sys.argv[1], sys.argv[2]
tag = sys.argv[3] if len(sys.argv) > 3 else "sft_v7"
up = "/content/upload"
os.makedirs(up, exist_ok=True)
# Each Kaggle version replaces the dataset's files and a fresh runtime starts with an empty upload folder, so the first
# upload carries forward the adapters still under comparison (v7's vanished when v8b was uploaded, 2026-10-11).
KEEP = [k for k in os.environ.get("KEEP_ADAPTERS", "sft_v8b_r64_e1").split(",") if k and not k.startswith(tag + "_")]
if not any(n.endswith("__adapter_model.safetensors") for n in os.listdir(up)):
    for keep in KEEP:
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            name = f"{keep}__{f}"
            subprocess.run(["kaggle", "datasets", "download", "raydestar/gemma-lora-adapters", "-f", name, "-p", up, "-q"],
                           capture_output=True, text=True)
            if os.path.exists(os.path.join(up, name + ".zip")):
                shutil.unpack_archive(os.path.join(up, name + ".zip"), up)
                os.remove(os.path.join(up, name + ".zip"))
            print("kept" if os.path.exists(os.path.join(up, name)) else "COULD NOT KEEP", name, flush=True)
for f in ("adapter_config.json", "adapter_model.safetensors"):
    shutil.copy(os.path.join(src, f), os.path.join(up, f"{tag}_r64_e{epoch}__{f}"))
log = os.path.join(os.path.dirname(src.rstrip("/")), "train_log.json")
if os.path.exists(log):
    shutil.copy(log, os.path.join(up, f"{tag}_r64__train_log.json"))
json.dump({"title": "gemma-lora-adapters", "id": "raydestar/gemma-lora-adapters", "licenses": [{"name": "other"}]},
          open(os.path.join(up, "dataset-metadata.json"), "w"))
r = subprocess.run(["kaggle", "datasets", "version", "-p", up, "-m", f"{tag} epoch {epoch} {time.strftime('%H:%M')}"],
                   capture_output=True, text=True)
if r.returncode != 0:  # first upload: the dataset does not exist yet
    r = subprocess.run(["kaggle", "datasets", "create", "-p", up], capture_output=True, text=True)
print(r.stdout[-800:], r.stderr[-800:], flush=True)
sys.exit(r.returncode)
