"""Build LoRA probe contexts from exact-engine traces: the conversation just before a successful base-model edit.

    python dev/lora/probe_contexts.py --out eval/lora/probe_contexts.jsonl [--per-trace 2] [--max 40]

Source: the base arm (bf-tools36) of the held-out LoRA evals (Kaggle runs 2026-10-10/11), so no context comes from
training tasks. Each line: {"task", "step", "messages" (OpenAI chat format with reasoning_content, as ADK sends it),
"tools" (bf-tools36 schemas), "target" (the base model's successful edit_file arguments)}. Used by
dev/colab/probe_lora.py to compare base vs adapters on copy fidelity (is the edit's old_string verbatim in what the
model has read?) and on reasoning loops.
"""

import argparse
import ast
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNS = ["20261011-loraeval-v8b-A", "20261011-loraeval-v8b-B", "20261010-loraeval-A", "20261010-loraeval-B"]


def lit(x):
    if isinstance(x, (dict, list)) or x is None:
        return x
    try:
        return ast.literal_eval(x)
    except (ValueError, SyntaxError):
        return None


def messages_of(steps):
    """Yield (step index, messages before this step, this step's tool calls, observation dict)."""
    msgs = []
    for i, st in enumerate(steps):
        if st["source"] == "system":
            msgs.append({"role": "system", "content": st["message"]})
            continue
        if st["source"] == "user":
            msgs.append({"role": "user", "content": st["message"]})
            continue
        calls = lit(st.get("tool_calls")) or []
        if not calls:
            continue
        obs = lit(st.get("observation")) or {}
        yield i, [dict(m) for m in msgs], calls, obs
        tool_calls = [{"id": c["tool_call_id"], "type": "function",
                       "function": {"name": c["function_name"], "arguments": json.dumps(c.get("arguments") or {})}}
                      for c in calls]
        msgs.append({"role": "assistant", "content": "", "reasoning_content": st.get("message") or "",
                     "tool_calls": tool_calls})
        msgs.append({"role": "tool", "tool_call_id": calls[0]["tool_call_id"], "content": obs.get("content", "")})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="eval/lora/probe_contexts.jsonl")
    ap.add_argument("--per-trace", type=int, default=2)
    ap.add_argument("--max", type=int, default=40)
    a = ap.parse_args()
    tools = json.load(open(os.path.join(ROOT, "eval/lora/tools_bf-tools36.json"), encoding="utf-8"))
    out, seen_tasks = [], set()
    for run in RUNS:
        for tr in sorted(glob.glob(os.path.join(ROOT, "eval/kaggle-bench", run, "bench/results/bf-tools36/traces/*.json"))):
            task = os.path.basename(tr)[len("trace_"):-len(".json")]
            if task in seen_tasks:
                continue
            steps = json.load(open(tr, encoding="utf-8"))["steps"]
            n = 0
            for i, msgs, calls, obs in messages_of(steps):
                c = calls[0]
                if c["function_name"] != "edit_file":
                    continue
                status = (json.loads(obs.get("content") or "{}") if (obs.get("content") or "").startswith("{") else {}).get("status")
                if status != "ok" or len(msgs) < 4:
                    continue
                out.append({"task": task, "step": i, "messages": msgs, "tools": tools, "target": c.get("arguments")})
                n += 1
                if n >= a.per_trace:
                    break
            if n:
                seen_tasks.add(task)
            if len(out) >= a.max:
                break
        if len(out) >= a.max:
            break
    with open(os.path.join(ROOT, a.out), "w", encoding="utf-8") as f:
        for r in out[:a.max]:
            f.write(json.dumps(r) + "\n")
    print(json.dumps({"contexts": len(out[:a.max]), "tasks": len(seen_tasks), "out": a.out}))


if __name__ == "__main__":
    main()
