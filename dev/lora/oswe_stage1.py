"""Stage 1 for nvidia/Open-SWE-Traces (OpenHands slices): stream Parquet files, keep short, clean, resolved trajectories.

Source (owner-approved stream 2026-10-10): huggingface.co/datasets/nvidia/Open-SWE-Traces, CC-BY-4.0. Default slice
data/openhands/deepseek_v4_flash_0731 (generator DeepSeek-V4-Flash, MIT; tasks from Scale-SWE and SWE-rebench-V2).
Reads one Parquet file at a time over HTTP (HfFileSystem) and writes only kept rows, in the Nebius stage-1 shape that
dev/lora/convert_openhands.py converts (trajectory = messages; model_patch = the trajectory's own final patch).
The dataset's reference_patch (the upstream fix) is dropped on read and never written.

Filters: resolved == 1; Python; repo not one of our evaluation repos; at most MAX_CALLS real tool calls (think and
task_tracker excluded); no insert/undo_edit; no interactive bash input; rough size cap.

Run in the 0213 harness venv (needs pyarrow):
    python dev/lora/oswe_stage1.py [--slice openhands/deepseek_v4_flash_0731] [--out eval/lora/oswe_stage1.jsonl]
"""

import argparse
import collections
import json
import time

import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

EXCLUDE_REPOS = {"fastapi/fastapi", "textualize/rich"}
MAX_CALLS = 36
MAX_CHARS = 120_000
SOFT_TOOLS = {"think", "task_tracker"}
COLS = ["instance_id", "repo", "license", "language", "trajectory_id", "messages", "resolved", "metadata"]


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
    if (row["language"] or "").lower() != "python":
        return "not python"
    if (row["repo"] or "").lower() in EXCLUDE_REPOS:
        return "evaluation repo"
    calls, chars = 0, 0
    for m in row["messages"]:
        chars += len(m.get("content") or "") + len(m.get("reasoning_content") or "")
        for c in m.get("tool_calls") or []:
            name, a = (c.get("function") or {}).get("name"), args_of(c)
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
    if not ((row["metadata"] or {}).get("model_patch") or {}).get("patch"):
        return "no model patch"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slice", default="openhands/deepseek_v4_flash_0731")
    ap.add_argument("--out", default="eval/lora/oswe_stage1.jsonl")
    ap.add_argument("--limit-files", type=int)
    a = ap.parse_args()
    fs = HfFileSystem()
    files = sorted(fs.glob(f"datasets/nvidia/Open-SWE-Traces/data/{a.slice}/*/*.parquet"))[:a.limit_files]
    teacher = a.slice.split("/")[-1]
    reasons, repos, kept = collections.Counter(), collections.Counter(), 0
    with open(a.out, "w", encoding="utf-8") as out:
        for k, path in enumerate(files):
            t0 = time.time()
            with fs.open(path, "rb", block_size=16 * 2**20) as f:
                pf = pq.ParquetFile(f)
                for g in range(pf.metadata.num_row_groups):
                    for row in pf.read_row_group(g, columns=COLS).to_pylist():
                        why = judge(row)
                        if why:
                            reasons[why] += 1
                            continue
                        meta = row.pop("metadata") or {}
                        pending = []  # tool results follow their calls in order but carry no tool_call_id
                        for m in row["messages"]:
                            for c in m.get("tool_calls") or []:
                                c["function"]["arguments"] = args_of(c)
                                pending.append(c.get("id"))
                            if m["role"] == "tool" and not m.get("tool_call_id"):
                                m["tool_call_id"] = pending.pop(0) if pending else None
                        out.write(json.dumps({
                            "trajectory_id": row["trajectory_id"], "instance_id": row["instance_id"], "repo": row["repo"],
                            "trajectory": row["messages"], "model_patch": meta["model_patch"]["patch"],
                            "exit_status": "submit", "resolved": 1,
                            "source": f"nvidia/Open-SWE-Traces {a.slice} (CC-BY-4.0; {teacher}; repo license {row['license']})",
                        }) + "\n")
                        kept += 1
                        repos[row["repo"]] += 1
            print(f"file {k + 1}/{len(files)} {path.split('/')[-2]}: kept so far {kept}, {time.time() - t0:.0f}s", flush=True)
    print(json.dumps({"kept": kept, "distinct_repos": len(repos), "rejected": dict(reasons.most_common()),
                      "top_repos": repos.most_common(8)}, indent=1))


if __name__ == "__main__":
    main()
