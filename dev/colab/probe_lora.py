"""LoRA probe on the serving engine: copy fidelity and reasoning loops, base vs adapters, same contexts.

    python probe_lora.py --contexts probe_contexts.jsonl --models base,v7,v8b --base-url http://127.0.0.1:8001/v1 --out probe.json

Expects a vLLM OpenAI server serving the competition model as "base" with the adapters as LoRA modules (see
dev/colab/probe_lora.sh). Each context is a real exact-engine conversation cut just before a successful base-model
edit (dev/lora/probe_contexts.py). For every model it asks for the next step (temperature 0.2, thinking on) and records:
  made_edit   the next call is edit_file
  grounded    that edit's old_string appears verbatim in tool output the model has seen (the copy-fidelity measure)
  looping     the step's reasoning repeats itself (a sentence 4+ times, >30% duplicate sentences)
  capped      generation stopped at max_tokens
Prints a per-model summary and writes all rows to --out.
"""

import argparse
import collections
import concurrent.futures
import json
import re
import time
import urllib.request


def seen_text(messages):
    out = []
    for m in messages:
        if m["role"] != "tool":
            continue
        c = m.get("content") or ""
        try:
            d = json.loads(c)
            if isinstance(d, dict):
                c = "\n".join(str(d.get(k, "")) for k in ("content", "stdout", "stderr", "diff"))
        except ValueError:
            pass
        out.append(c)
    return "\n".join(out)


def looping(text):
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if len(s.strip()) > 20]
    if len(sents) < 6:
        return False
    counts = collections.Counter(sents)
    return counts.most_common(1)[0][1] >= 4 and 1 - len(counts) / len(sents) > 0.3


def ask(base_url, model, ctx, max_tokens):
    body = {"model": model, "messages": ctx["messages"], "tools": ctx["tools"], "tool_choice": "auto",
            "temperature": 0.2, "top_p": 0.95, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": True}}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        resp = json.loads(r.read())
    ch = resp["choices"][0]
    msg = ch["message"]
    calls = msg.get("tool_calls") or []
    name = calls[0]["function"]["name"] if calls else None
    args = {}
    if calls:
        try:
            args = json.loads(calls[0]["function"]["arguments"] or "{}")
        except ValueError:
            args = {"_unparsed": calls[0]["function"]["arguments"]}
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    old = args.get("old_string") if name == "edit_file" else None
    return {"task": ctx["task"], "step": ctx["step"], "model": model, "call": name,
            "made_edit": name == "edit_file", "grounded": bool(old) and old in seen_text(ctx["messages"]),
            "looping": looping(reasoning), "capped": ch.get("finish_reason") == "length",
            "reasoning_chars": len(reasoning), "completion_tokens": resp.get("usage", {}).get("completion_tokens"),
            "seconds": round(time.time() - t0, 1), "old_string": (old or "")[:400],
            "target_old_string": (ctx["target"].get("old_string") or "")[:400]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--contexts", default="probe_contexts.jsonl")
    ap.add_argument("--models", default="base,v7,v8b")
    ap.add_argument("--base-url", default="http://127.0.0.1:8001/v1")
    ap.add_argument("--out", default="probe.json")
    ap.add_argument("--max-tokens", type=int, default=6144)
    ap.add_argument("--workers", type=int, default=6)
    # Runaway generations (>= 2000 completion tokens) were ~7% of the v7/v8b adapters' bench calls vs ~1.6% of base's
    # (2026-10-11), too rare to see with one sample per context; repeat each context.
    ap.add_argument("--samples", type=int, default=1)
    a = ap.parse_args()
    ctxs = [json.loads(line) for line in open(a.contexts, encoding="utf-8") if line.strip()]
    jobs = [(m, c) for c in ctxs for m in a.models.split(",") for _ in range(a.samples)]
    rows = []
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        futs = {pool.submit(ask, a.base_url, m, c, a.max_tokens): (m, c["task"]) for m, c in jobs}
        for i, f in enumerate(concurrent.futures.as_completed(futs), 1):
            try:
                rows.append(f.result())
            except Exception as e:  # keep going; record the failure
                m, t = futs[f]
                rows.append({"task": t, "model": m, "error": f"{type(e).__name__}: {e}"[:300]})
            if i % 10 == 0:
                print(f"{i}/{len(jobs)} done", flush=True)
    json.dump(rows, open(a.out, "w"), indent=1)
    print(f"{'model':6s} {'n':>3s} {'edit':>5s} {'grounded/edit':>14s} {'loop':>5s} {'capped':>6s} {'>=2k':>5s} {'tok':>6s} "
          f"{'err':>4s}")
    for m in a.models.split(","):
        r = [x for x in rows if x["model"] == m]
        ok = [x for x in r if "error" not in x]
        edits = [x for x in ok if x["made_edit"]]
        g = sum(x["grounded"] for x in edits)
        tok = sum(x["completion_tokens"] or 0 for x in ok) / max(len(ok), 1)
        long = sum((x["completion_tokens"] or 0) >= 2000 for x in ok)
        print(f"{m:6s} {len(r):3d} {len(edits):5d} {f'{g}/{len(edits)}':>14s} {sum(x['looping'] for x in ok):5d} "
              f"{sum(x['capped'] for x in ok):6d} {long:5d} {tok:6.0f} {len(r) - len(ok):4d}", flush=True)


if __name__ == "__main__":
    main()
