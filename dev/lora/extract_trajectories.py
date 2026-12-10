"""Turn logged agent trajectories into chat-format fine-tuning examples (rejection-sampling SFT data) and report sizes.

Reads dev-loop runs (eval/dev-loop/<run>/<group>/task_results.jsonl + traces/trace_<task>.json, ATIF traces with the
system prompt, task prompt, and every model turn: visible reasoning, tool call, tool result). Keeps resolved runs only,
never the reserved confirmation/sentinel tasks or quarantined ones, caps examples per task, and writes JSONL with
OpenAI-style messages (assistant turns carry `reasoning_content` + `tool_calls`; tool results as `tool` messages).

    python dev/lora/extract_trajectories.py [--max-per-task 4] [--out eval/lora/trajectories.jsonl]

Token counts are estimates (~3.3 characters per token for this mix of code and English); the harness's own
per-call prompt_tokens are also reported (they reflect compaction, i.e. what the model actually saw).
"""

import argparse
import ast
import collections
import glob
import json
import os
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPLIT = ROOT / "official/competition/experiment-split-v1.json"
QUARANTINED = {"fastapi_14482"}  # AGENTS.md: never reopen
CHARS_PER_TOKEN = 3.3
HOSTED_MINUTES = 8  # budgetfit-family bundles: eval_config max_time_minutes


def reserved_tasks():
    splits = json.load(open(SPLIT, encoding="utf-8"))["splits"]
    out = set(QUARANTINED)
    for name in ("confirmation", "singleton_sentinel"):
        for t in splits.get(name, []):
            out.add(t if isinstance(t, str) else t.get("instance_id"))
    return out


def as_obj(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            try:
                return ast.literal_eval(v)
            except (ValueError, SyntaxError):
                return v
    return v


def to_messages(trace):
    msgs, final_ctx, pending_thought = [], 0, []
    for st in trace["steps"]:
        src = st.get("source")
        if src == "system":
            msgs.append({"role": "system", "content": st.get("message", "")})
        elif src == "user":
            # Local runs are time-scaled (e.g. "3.2 minutes" at x1/2.5); training data shows the hosted budget.
            msgs.append({"role": "user", "content": re.sub(r"Time allowance: [\d.]+ minutes", f"Time allowance: {HOSTED_MINUTES} minutes",
                                                           st.get("message", ""))})
        elif src == "agent":
            calls = as_obj(st.get("tool_calls")) or []
            extra = as_obj(st.get("extra")) or {}
            etype = extra.get("event_type") if isinstance(extra, dict) else None
            m = as_obj(st.get("metrics")) or {}
            comp_toks = (m.get("completion_tokens") or 0) if isinstance(m, dict) else 0
            if isinstance(m, dict):
                final_ctx = max(final_ctx, (m.get("prompt_tokens") or 0) + comp_toks)
            if not calls and etype == "thinking":
                if (st.get("message") or "").strip():
                    pending_thought.append(st.get("message", ""))
                continue
            if calls:
                reasoning = "\n".join(x for x in pending_thought + [st.get("message", "")] if x.strip())
                msg = {"role": "assistant", "content": "", "reasoning_content": reasoning,
                       "tool_calls": [{"id": c.get("tool_call_id"), "type": "function",
                                       "function": {"name": c.get("function_name"),
                                                    "arguments": json.dumps(c.get("arguments") or {})}} for c in calls]}
                if comp_toks:
                    msg["completion_tokens"] = comp_toks
                msgs.append(msg)
            else:
                reasoning = "\n".join(x for x in pending_thought if x.strip())
                content = st.get("message", "")
                if msgs and msgs[-1]["role"] == "assistant" and not msgs[-1].get("tool_calls"):
                    prev = msgs[-1]
                    if reasoning:
                        prev["reasoning_content"] = "\n".join(
                            x for x in [prev.get("reasoning_content") or "", reasoning] if x.strip()
                        )
                    if content.strip() and content.strip() != (prev.get("content") or "").strip():
                        prev["content"] = "\n".join(
                            x for x in [prev.get("content") or "", content] if x.strip()
                        )
                    if comp_toks:
                        prev["completion_tokens"] = (prev.get("completion_tokens") or 0) + comp_toks
                else:
                    msg = {"role": "assistant", "content": content, "reasoning_content": reasoning}
                    if comp_toks:
                        msg["completion_tokens"] = comp_toks
                    msgs.append(msg)
            pending_thought = []
            obs = as_obj(st.get("observation"))
            if calls and obs is not None:
                content = obs.get("content") if isinstance(obs, dict) else obs
                msgs.append({"role": "tool", "tool_call_id": calls[0].get("tool_call_id"), "content": str(content)})
    if pending_thought:
        thought_str = "\n".join(x for x in pending_thought if x.strip())
        if msgs and msgs[-1]["role"] == "assistant" and not msgs[-1].get("tool_calls"):
            msgs[-1]["reasoning_content"] = "\n".join(
                x for x in [msgs[-1].get("reasoning_content") or "", thought_str] if x.strip()
            )
        else:
            msgs.append({"role": "assistant", "content": thought_str, "reasoning_content": ""})
    return msgs, final_ctx


def example(task, run, tool_calls, trace_path, engine):
    msgs, ctx = to_messages(json.load(open(trace_path, encoding="utf-8")))
    chars = sum(len(m.get("content") or "") + len(m.get("reasoning_content") or "")
                + sum(len(c["function"]["arguments"]) for c in m.get("tool_calls", [])) for m in msgs)
    return {"task": task, "run": run, "engine": engine, "tool_calls": tool_calls, "messages": msgs,
            "est_tokens": int(chars / CHARS_PER_TOKEN), "final_context_tokens": ctx}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="eval/dev-loop/2026*")
    ap.add_argument("--kaggle", default="eval/kaggle-bench/2026*/bench/summary.json",
                    help="Kaggle GPU bench summaries (exact hosted engine); '' to skip")
    ap.add_argument("--max-per-task", type=int, default=4)
    ap.add_argument("--out", default="eval/lora/trajectories.jsonl")
    a = ap.parse_args()
    banned = reserved_tasks()
    per_task = collections.defaultdict(list)
    skipped = collections.Counter()
    for results in sorted(glob.glob(os.path.join(ROOT, a.runs, "*", "task_results.jsonl"))):
        if "STOPPED" in results or "smoke" in results:
            continue
        group = os.path.dirname(results)
        run = os.path.basename(os.path.dirname(group))
        for line in open(results, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            task = r["instance_id"]
            if not r.get("resolved"):
                skipped["unresolved"] += 1
                continue
            if task in banned:
                skipped["reserved/quarantined task"] += 1
                continue
            path = os.path.join(group, "traces", f"trace_{task}.json")
            if not os.path.exists(path):
                skipped["no trace"] += 1
                continue
            per_task[task].append(example(task, run, r.get("tool_calls"), path, "local"))
    # Kaggle GPU bench: outcomes in summary.json, traces next to it (paths in the summary are the notebook's).
    for summary in sorted(glob.glob(os.path.join(ROOT, a.kaggle))) if a.kaggle else []:
        bench = os.path.dirname(summary)
        run = "kaggle-" + os.path.basename(os.path.dirname(bench))
        for r in json.load(open(summary, encoding="utf-8")).get("runs", []):
            task = r.get("task")
            if not r.get("resolved"):
                skipped["unresolved"] += 1
                continue
            if task in banned:
                skipped["reserved/quarantined task"] += 1
                continue
            path = os.path.join(bench, "results", r["bundle"], "traces", f"trace_{task}.json")
            if not os.path.exists(path):
                skipped["no trace"] += 1
                continue
            per_task[task].append(example(task, f"{run}/{r['bundle']}", r.get("tool_calls"), path, "kaggle"))
    examples = []
    for task, items in per_task.items():
        items.sort(key=lambda x: (x["tool_calls"] or 99))  # prefer shorter (more efficient) successes
        examples += items[:a.max_per_task]
        skipped["over per-task cap"] += max(0, len(items) - a.max_per_task)
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex) + "\n")
    toks = sorted(e["est_tokens"] for e in examples)
    ctxs = sorted(e["final_context_tokens"] for e in examples)
    repos = collections.Counter(e["task"].split("_")[0] for e in examples)
    asst = sum(sum(1 for m in e["messages"] if m["role"] == "assistant") for e in examples)
    print(json.dumps({
        "examples": len(examples), "distinct_tasks": len(per_task), "by_repo": dict(repos),
        "assistant_turns": asst, "skipped": dict(skipped), "excluded_tasks": len(banned),
        "est_tokens_per_example": {"median": toks[len(toks) // 2], "p90": toks[int(len(toks) * .9)], "max": toks[-1]},
        "final_context_tokens": {"median": ctxs[len(ctxs) // 2], "max": ctxs[-1]},
        "est_total_tokens": sum(toks), "out": str(out.relative_to(ROOT)),
    }, indent=1))


if __name__ == "__main__":
    main()
