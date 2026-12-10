"""Called by train_qlora.py --on-epoch after each epoch checkpoint:  python on_epoch.py <epoch dir> <epoch>

Verifies the export (adapter_check.verify_adapter: 840 tensors, names, shapes against the base checkpoint, k_eq_v
mirror, r/alpha), copies it flat into the results upload folder as <tag>_e<N>__adapter_config.json /
__adapter_model.safetensors (the GPU bench's adapter_sources layout) with the train log so far, and versions the
private results dataset, so a lost session keeps every finished epoch. A failed check is recorded, not fatal: the
adapter is still uploaded, marked by <tag>_e<N>__verify.json, and the launcher refuses to probe it.
Settings come from the JSON file named by RFT_ON_EPOCH_CFG (written by launch.py).
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapter_check  # noqa: E402


def upload(up, slug, message, timeout=1800):
    """Version the dataset (create it on the first upload if it does not exist). Returns the exit code."""
    meta = {"title": slug.split("/", 1)[1], "id": slug, "isPrivate": True, "licenses": [{"name": "other"}]}
    (Path(up) / "dataset-metadata.json").write_text(json.dumps(meta))
    r = subprocess.run(["kaggle", "datasets", "version", "-p", str(up), "-m", message], capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode != 0:
        print("version failed, trying create:", r.stdout[-400:], r.stderr[-400:], flush=True)
        r = subprocess.run(["kaggle", "datasets", "create", "-p", str(up)], capture_output=True, text=True,
                           timeout=timeout)
    print("UPLOAD", r.returncode, r.stdout[-600:], r.stderr[-400:], flush=True)
    return r.returncode


def main(epoch_dir, epoch):
    cfg = json.loads(Path(os.environ["RFT_ON_EPOCH_CFG"]).read_text())
    shapes = {k: tuple(v) for k, v in json.loads(Path(cfg["base_shapes"]).read_text()).items()}
    report = adapter_check.verify_adapter(epoch_dir, shapes, cfg["k_eq_v_layers"], cfg["rank"], cfg["alpha"])
    report.update(epoch=int(epoch), checked_at=time.time())
    print("VERIFY", json.dumps(report), flush=True)
    up = Path(cfg["upload_dir"])
    up.mkdir(parents=True, exist_ok=True)
    tag = f"{cfg['tag']}_e{epoch}"
    for f in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copy2(Path(epoch_dir) / f, up / f"{tag}__{f}")
    (up / f"{tag}__verify.json").write_text(json.dumps(report, indent=1))
    log = Path(epoch_dir).parent / "train_log.json"
    if log.exists():
        shutil.copy2(log, up / f"{cfg['tag']}__train_log.json")
    for extra in cfg.get("copy_files", []):
        if Path(extra).exists():
            shutil.copy2(extra, up / Path(extra).name)
    rc = upload(up, cfg["results_dataset"], f"{tag} {'verified' if report['ok'] else 'FAILED-CHECK'} "
                                             f"{time.strftime('%H:%M')}")
    return 0 if report["ok"] and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
