"""Estimate how long each local task would take at hosted (Kaggle L4x4 vLLM) speed.

Local llama.cpp on the RTX 4090 with MTP decodes ~110 tok/s. The organizers' Getting
Started notebook (L4x4, TP=4) shows consecutive turns of ~230 and ~380 generated tokens
taking 10.5 s and 17.8 s, i.e. ~23 tok/s. Hosted prompt processing is less certain.

For each step: hosted time = local time + generated * (1/D_h - 1/D_l)
                                       + new_prompt * (1/P_h - 1/P_l).
Tool execution and harness overhead stay as measured locally. Compaction summary calls
are not in the trace, so hosted time is if anything underestimated.

A local PASS is predicted to survive hosted only if its last edit lands within the time
limit at hosted speed ("finish" = whole session fits; "edit" = last write fits, which
relies on the harness grading the working tree at timeout).

Usage: python dev/loop/hosted_time.py <run> [--limit-min 4] [--decode 23] [--prefill 1000]
"""

import argparse
import glob
import json
import os

LOCAL_DECODE = 110.0
LOCAL_PREFILL = 1500.0
EDIT_TOOLS = {"edit_file", "write_file"}


def task_times(trace_path, decode, prefill):
    steps = json.load(open(trace_path, encoding="utf-8"))["steps"]
    start = next((s["extra"]["elapsed_s"] for s in steps if s.get("source") == "user"), 0.0)
    extra = 0.0
    local_end = hosted_end = 0.0
    last_edit_hosted = None
    for s in steps:
        m = s.get("metrics") or {}
        if not m:
            continue
        gen = m.get("completion_tokens") or 0
        new_prompt = max((m.get("prompt_tokens") or 0) - (m.get("cached_tokens") or 0), 0)
        extra += gen * (1 / decode - 1 / LOCAL_DECODE) + new_prompt * (1 / prefill - 1 / LOCAL_PREFILL)
        local_end = s["extra"]["elapsed_s"] - start
        hosted_end = local_end + extra
        if any((c.get("function_name") in EDIT_TOOLS) for c in s.get("tool_calls") or []):
            last_edit_hosted = hosted_end
    return local_end, hosted_end, last_edit_hosted


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--limit-min", type=float, default=4.0)
    ap.add_argument("--decode", type=float, default=23.0)
    ap.add_argument("--prefill", type=float, default=1000.0)
    args = ap.parse_args()
    limit = args.limit_min * 60
    for run in args.runs:
        results = {}
        for path in glob.glob(os.path.join(run, "*", "task_results.jsonl")):
            for line in open(path, encoding="utf-8"):
                row = json.loads(line)
                results[row["instance_id"]] = row
        print(f"== {os.path.basename(run.rstrip('/'))}  limit {args.limit_min} min, "
              f"hosted decode {args.decode} tok/s, prefill {args.prefill} tok/s")
        survive_finish = survive_edit = local_pass = 0
        for task, row in sorted(results.items()):
            trace = glob.glob(os.path.join(run, "*", "traces", f"trace_{task}.json"))
            if not trace:
                continue
            local_t, hosted_t, edit_t = task_times(trace[0], args.decode, args.prefill)
            ok = bool(row.get("resolved"))
            fin = ok and hosted_t <= limit
            edt = ok and edit_t is not None and edit_t <= limit
            local_pass += ok
            survive_finish += fin
            survive_edit += edt
            if ok:
                print(f"  {task:15} PASS local {local_t:5.0f}s  hosted~{hosted_t:5.0f}s  "
                      f"last edit~{(edit_t or 0):5.0f}s  {'fits' if fin else ('edit fits' if edt else 'TOO SLOW')}")
        print(f"  local passes {local_pass}; hosted-speed survivors: whole session {survive_finish}, "
              f"last edit {survive_edit}")


if __name__ == "__main__":
    main()
