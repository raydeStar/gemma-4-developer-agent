"""Gzip rendered SFT files and split them into parts under 9 MB for browser upload to Google Drive (10 MB cap).

    python dev/colab/pack_data.py sft_v4      ->  dev/colab/upload/rendered_sft_v4_{train,val}.jsonl.gz.partNN
The Colab notebook (dev/colab/gemma_lora_train.ipynb) joins the parts in name order and decompresses them.
"""

import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PART = 9 * 2**20


def main():
    data = sys.argv[1]
    out = ROOT / "dev/colab/upload"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"rendered_{data}_*.gz.part*"):
        old.unlink()
    for split in ("train", "val"):
        name = f"rendered_{data}_{split}.jsonl"
        blob = gzip.compress((ROOT / "eval/lora" / name).read_bytes(), compresslevel=9)
        for i in range(0, len(blob), PART):
            (out / f"{name}.gz.part{i // PART:02d}").write_bytes(blob[i:i + PART])
        print(name, f"{len(blob) / 1e6:.1f} MB gzipped,", -(-len(blob) // PART), "parts")


if __name__ == "__main__":
    main()
