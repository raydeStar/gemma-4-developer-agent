#!/bin/bash
# LoRA probe on Colab (run from a notebook cell after gemma_bench.ipynb's install: needs /content/py312 and the model under
# /content/kaggle_input). Usage in a cell:  !bash /content/probe/probe_lora.sh
set -e
cd /content
mkdir -p probe adapters/v8b adapters/v9
get() {  # get <dataset> <file> <dest dir> [<rename to>]
  kaggle datasets download "$1" -f "$2" -p "$3" -q --force
  if [ -f "$3/$2.zip" ]; then (cd "$3" && unzip -o -q "$2.zip" && rm "$2.zip"); fi
  if [ -n "$4" ]; then mv "$3/$2" "$3/$4"; fi
}
get raydestar/gemma-lora-data probe_lora.py probe
get raydestar/gemma-lora-data probe_contexts.jsonl probe
for t in v8b:sft_v8b_r64_e1 v9:sft_v9_r64_e1; do
  n=${t%%:*}; p=${t##*:}
  for f in adapter_config.json adapter_model.safetensors; do get raydestar/gemma-lora-adapters "${p}__$f" adapters/$n "$f"; done
done
ls -la adapters/*
pkill -f "vllm.entrypoints" || true
sleep 5
MODEL=/content/kaggle_input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2
env -u PYTHONPATH /content/py312/bin/python -m vllm.entrypoints.openai.api_server --model "$MODEL" --served-model-name base \
  --port 8001 --max-model-len 32768 --gpu-memory-utilization 0.9 --enable-lora --max-loras 2 --max-lora-rank 64 \
  --lora-modules v8b=/content/adapters/v8b v9=/content/adapters/v9 \
  --tool-call-parser gemma4 --reasoning-parser gemma4 --enable-auto-tool-choice > /content/probe_vllm.log 2>&1 &
for i in $(seq 1 90); do curl -s localhost:8001/v1/models | grep -q '"base"' && break; sleep 10; done
curl -s localhost:8001/v1/models | grep -o '"id":"[^"]*"' | tr '\n' ' '; echo
env -u PYTHONPATH /content/py312/bin/python probe/probe_lora.py --contexts probe/probe_contexts.jsonl --models base,v8b,v9 --samples 2 --out /content/probe.json \
  | tee /content/probe_summary.txt
# Results to raydestar/gemma-colab-bench next to the bench runs (v7's adapter is only in an older dataset version, so
# the first 2026-10-11 probe compared base with v8b; probe 2 adds v9, 2 samples per context).
mkdir -p /content/bench_upload/lora-probe2
cp /content/probe.json /content/probe_summary.txt /content/bench_upload/lora-probe2/
tail -300 /content/probe_vllm.log > /content/bench_upload/lora-probe2/probe_vllm_tail.log
[ -f /content/bench_upload/dataset-metadata.json ] || echo '{"title": "gemma-colab-bench", "id": "raydestar/gemma-colab-bench", "licenses": [{"name": "other"}]}' > /content/bench_upload/dataset-metadata.json  # fresh runtime
kaggle datasets version -p /content/bench_upload --dir-mode zip -m lora-probe2 2>&1 | tail -2
