"""Predict hosted outcomes from local traces under vLLM's prompt ceiling.

Hosted vLLM 0.19.1 rejects a chat request whose prompt exceeds
max_model_len - max_completion_tokens (vllm/renderers/params.py `_token_len_check`;
the limit comes from the request in chat_completion/protocol.py `build_tok_params`).
ADK sends the bundle's max_output_tokens as max_completion_tokens (scorer default 16384).
The rejection crashes the task and the harness discards its patch. llama.cpp has no
such check, so a local run keeps going.

Each run's own cap is read from its bundle. A task is predicted to FAIL hosted if any
step's prompt crosses the line; otherwise its local outcome stands. Earlier steps are
identical either way, so this is exact up to tokenizer and template differences.

Usage: python dev/loop/prompt_ceiling.py eval/dev-loop/<run> [<run> ...]
"""

import glob
import json
import os
import re
import sys

WINDOW = 32768
SCORER_DEFAULT_MAX_OUTPUT = 16384
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def bundle_cap(run):
    try:
        bundle = json.load(open(os.path.join(run, "run.json"), encoding="utf-8"))["bundle"]
        text = open(os.path.join(ROOT, bundle, "agent.yaml"), encoding="utf-8").read()
    except (OSError, KeyError):
        return SCORER_DEFAULT_MAX_OUTPUT
    match = re.search(r"^\s*max_output_tokens:\s*(\d+)\s*$", text, re.MULTILINE)
    return int(match.group(1)) if match else SCORER_DEFAULT_MAX_OUTPUT


def task_prompts(trace_path):
    steps = json.load(open(trace_path, encoding="utf-8"))["steps"]
    return [(s.get("step_id"), (s.get("metrics") or {}).get("prompt_tokens"))
            for s in steps if (s.get("metrics") or {}).get("prompt_tokens")]


def predict(run):
    cap = bundle_cap(run)
    results = {}
    for path in glob.glob(os.path.join(run, "*", "task_results.jsonl")):
        for line in open(path, encoding="utf-8"):
            row = json.loads(line)
            results[row["instance_id"]] = row
    rows = []
    for task, row in sorted(results.items()):
        trace = glob.glob(os.path.join(run, "*", "traces", f"trace_{task}.json"))
        prompts = task_prompts(trace[0]) if trace else []
        peak = max((p for _, p in prompts), default=0)
        rejected_at = next((sid for sid, p in prompts if p + cap > WINDOW), None)
        local = bool(row.get("resolved"))
        rows.append({"task": task, "local": local, "peak_prompt": peak,
                     "rejected_at_step": rejected_at,
                     "hosted_predicted": local and rejected_at is None})
    return cap, rows


def main():
    for run in sys.argv[1:]:
        cap, rows = predict(run)
        print(f"== {os.path.basename(run.rstrip('/'))}  (max_output_tokens {cap}, prompt limit {WINDOW - cap})")
        for r in rows:
            note = f"rejected at step {r['rejected_at_step']}" if r["rejected_at_step"] else "never over"
            print(f"  {r['task']:15} local {'PASS' if r['local'] else 'fail'}  "
                  f"hosted {'PASS' if r['hosted_predicted'] else 'fail'}  peak {r['peak_prompt']:6}  {note}")
        local = sum(r["local"] for r in rows)
        hosted = sum(r["hosted_predicted"] for r in rows)
        print(f"  local {local}/{len(rows)}  ->  hosted-predicted {hosted}/{len(rows)}")


if __name__ == "__main__":
    main()
