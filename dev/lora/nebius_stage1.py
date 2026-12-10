"""Stage 1: stream the Nebius SWE-rebench OpenHands trajectories and keep short, clean, successful ones (no full download).

Source: huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories (CC-BY-4.0; generated with
Qwen3-Coder-480B-A35B-Instruct via OpenHands v0.54). Reads one Parquet row group at a time over HTTP range requests
(HfFileSystem), filters in memory, and writes only the kept rows. Attribution: Trofimova et al. 2025, Nebius blog.

Filters (cheap, before conversion to our tools):
  resolved == 1 and the agent submitted; repo not one of our evaluation repos; at most MAX_CALLS real tool calls
  (think/task_tracker excluded); no str_replace_editor insert/undo_edit; no interactive bash input; rough size cap.

Run in the 0213 harness venv:  python dev/lora/nebius_stage1.py [--out eval/lora/nebius_stage1.jsonl]
"""

import argparse
import collections
import json
import sys
import time

import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

PATH = "datasets/nebius/SWE-rebench-openhands-trajectories/trajectories.parquet"
EXCLUDE_REPOS = {"fastapi/fastapi", "textualize/rich"}  # our evaluation repos (compared lower-case)
MAX_CALLS = 36           # our harness budget
MAX_CHARS = 120_000      # ~32K tokens at ~3.5 chars/token; exact token filter happens after conversion
SOFT_TOOLS = {"think", "task_tracker"}


def args_of(call):
    a = (call.get("function") or {}).get("arguments")
    if isinstance(a, str):
        try:
            return json.loads(a)
        except ValueError:
            return {}
    return a or {}


def judge(row):
    if row["resolved"] != 1:
        return "unresolved"
    if "submit" not in (row["exit_status"] or ""):
        return "no submit"
    if (row["repo"] or "").lower() in EXCLUDE_REPOS:
        return "evaluation repo"
    calls, chars = 0, 0
    for m in row["trajectory"]:
        chars += len(m.get("content") or "")
        for c in m.get("tool_calls") or []:
            name = (c.get("function") or {}).get("name")
            a = args_of(c)
            chars += len(json.dumps(a))
            if name in SOFT_TOOLS:
                continue
            calls += 1
            if name == "str_replace_editor" and a.get("command") in ("insert", "undo_edit"):
                return "insert/undo_edit"
            if name == "execute_bash" and str(a.get("is_input", "false")).lower() == "true":
                return "interactive input"
            if name not in ("execute_bash", "str_replace_editor", "finish"):
                return f"unknown tool {name}"
    if calls > MAX_CALLS:
        return "too many calls"
    if chars > MAX_CHARS:
        return "too long"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="eval/lora/nebius_stage1.jsonl")
    a = ap.parse_args()
    fs = HfFileSystem()
    reasons, repos, kept = collections.Counter(), collections.Counter(), 0
    cols = ["trajectory_id", "instance_id", "repo", "trajectory", "model_patch", "exit_status", "resolved"]
    with fs.open(PATH, "rb", block_size=16 * 2**20) as f, open(a.out, "w", encoding="utf-8") as out:
        pf = pq.ParquetFile(f)
        for g in range(pf.metadata.num_row_groups):
            t0 = time.time()
            rows = pf.read_row_group(g, columns=cols).to_pylist()
            for row in rows:
                why = judge(row)
                if why:
                    reasons[why] += 1
                    continue
                for m in row["trajectory"]:
                    for c in m.get("tool_calls") or []:
                        c["function"]["arguments"] = args_of(c)
                out.write(json.dumps(row) + "\n")
                kept += 1
                repos[row["repo"]] += 1
            print(f"row group {g + 1}/{pf.metadata.num_row_groups}: {len(rows)} rows, kept so far {kept}, "
                  f"{time.time() - t0:.0f}s", flush=True)
    print(json.dumps({"kept": kept, "distinct_repos": len(repos), "rejected": dict(reasons.most_common()),
                      "top_repos": repos.most_common(10)}, indent=1))


if __name__ == "__main__":
    sys.exit(main())
