"""LLM quality judge for SFT examples: classify and score only, never rewrite the data (owner-approved, cheap).

Model: deepseek/deepseek-v3.2 on OpenRouter (open weights, MIT license; unrelated to the Qwen3-Coder model that
generated the Nebius trajectories, so it is not grading its own work). Temperature 0, strict JSON. Spend goes through
the shared OpenRouter ledger (eval/dev-loop/openrouter_spend.json) with its daily cap, plus a per-run cap.

    python dev/lora/judge_sft.py IN.jsonl [IN2.jsonl ...] --out eval/lora/judgments.jsonl [--limit N] [--tasks a,b]
"""

import argparse
import concurrent.futures
import json
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dev/loop"))
from api_proxy import SpendGuard, api_key  # noqa: E402

MODEL = "deepseek/deepseek-v3.2"
LEDGER = str(ROOT / "eval/dev-loop/openrouter_spend.json")
DAILY_CAP = 8.0  # same cap the API proxy uses for this ledger

RUBRIC = """You audit training examples for fine-tuning a coding agent. Each example is one complete session of the agent
fixing a GitHub issue inside a specific harness. The harness gives the agent these tools: run_command (shell in the
repository at /workspace), read_file, edit_file (exact string replacement), write_file, submit_patch, get_status, and
code-graph tools. The agent's private reasoning is shown before each tool call. Tool results are truncated for brevity:
do not penalize truncation.

All of these sessions fixed the issue, so do NOT grade whether the fix was correct. Grade whether the session is good
TRAINING DATA for this harness, whose rules are: at most 36 tool calls; edit a source file by about step 12; never run
whole test suites (bare `pytest`, `pytest .`, `unittest discover`), only targeted tests; never create or edit test
files; the agent works alone (there is no user to talk to). Be a strict reviewer: most sessions have some defect.
Report EVIDENCE, quoting briefly. Return strict JSON with exactly these keys:
{"foreign_instructions": ["quote"], // reasoning that addresses a user ("I'll help you", "as you asked") or follows
                                     // instructions not in the TASK (numbered "phases", "the steps you outlined")
 "missing_context": ["quote"],      // reasoning that refers to results, files, errors or steps that never appear above
 "wasted_steps": [step numbers],    // repeats an earlier read/command, or explores clearly irrelevant things
 "broad_test_runs": [step numbers], // runs a whole test suite instead of a targeted test
 "first_source_edit_step": number or null, // first edit_file/write_file on a non-test source file
 "verified": true/false,            // ran a targeted test or reproduction of the fix before submitting
 "final_reply_accurate": true/false,// final reply matches what the session actually did
 "overall": 1-5,                    // an integer 1..5, never -1 or null; 5 only if no defects of the kinds above; 3 = usable with minor defects;
                                     // 1-2 = should not be trained on
 "summary": "one sentence on the session's quality as training data"}"""


def compact(ex, max_steps=60):
    lines = []
    m = ex["messages"]
    task = m[1]["content"]
    task = task.split("## Task Budget")[0].strip()
    lines.append("TASK:\n" + task[:3000])
    step = 0
    for x in m[2:]:
        if x["role"] == "assistant" and x.get("tool_calls"):
            step += 1
            if step > max_steps:
                lines.append("[... more steps omitted ...]")
                break
            c = x["tool_calls"][0]["function"]
            args = c["arguments"] if isinstance(c["arguments"], str) else json.dumps(c["arguments"])
            lines.append(f"\nSTEP {step} REASONING: {(x.get('reasoning_content') or '').strip()[:700]}")
            lines.append(f"STEP {step} CALL: {c['name']} {args[:500]}")
        elif x["role"] == "tool" and step <= max_steps:
            lines.append(f"STEP {step} RESULT (truncated): {(x.get('content') or '')[:300]}")
        elif x["role"] == "assistant":
            lines.append("\nFINAL REPLY: " + (x.get("content") or "")[:800])
    return "\n".join(lines)


def ask(key, text, model=MODEL, json_mode=True):
    body = {"model": model, "temperature": 0, "max_tokens": 1200, "usage": {"include": True},
            "messages": [{"role": "system", "content": RUBRIC}, {"role": "user", "content": text}]}
    if json_mode:  # some OpenRouter providers reject response_format with HTTP 400; --no-json-mode retries without it
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    resp = json.load(urllib.request.urlopen(req, timeout=300))
    content = resp["choices"][0]["message"]["content"]
    usage = resp.get("usage") or {}
    return json.loads(content[content.find("{"): content.rfind("}") + 1]), float(usage.get("cost") or 0), usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", default="eval/lora/judgments.jsonl")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tasks")
    ap.add_argument("--run-cap", type=float, default=3.0)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--no-json-mode", action="store_true")
    ap.add_argument("--model", default=MODEL, help="a second judge from another family, e.g. qwen/qwen3-235b-a22b-2507")
    a = ap.parse_args()
    key = api_key("OPENROUTER_API_KEY")
    guard = SpendGuard(LEDGER, DAILY_CAP)
    done = set()
    out_path = ROOT / a.out
    if out_path.exists():
        done = {(j["task"], j["run"]) for j in map(json.loads, open(out_path, encoding="utf-8"))}
    todo = []
    for path in a.inputs:
        for line in open(ROOT / path, encoding="utf-8"):
            ex = json.loads(line)
            if a.tasks and ex["task"] not in a.tasks.split(","):
                continue
            if (ex["task"], ex["run"]) not in done:
                todo.append((path, ex))
    if a.limit:
        todo = todo[:a.limit]
    spent, lock = [0.0], threading.Lock()

    def one(item):
        path, ex = item
        with lock:
            if spent[0] >= a.run_cap or not guard.allowed():
                return None
        try:
            verdict, cost, usage = ask(key, compact(ex), a.model, not a.no_json_mode)
        except Exception as e:  # record failures, never drop silently
            verdict, cost, usage = {"error": repr(e)[:300]}, 0.0, {}
        with lock:
            spent[0] += cost
            guard.add(cost)
        return {"task": ex["task"], "run": ex["run"], "source": ex["run"].split(":", 1)[0] if ":" in ex["run"] else "own",
                "file": path, "model": a.model, "verdict": verdict, "cost": cost, "prompt_tokens": usage.get("prompt_tokens")}

    with open(out_path, "a", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(a.concurrency) as pool:
        for row in pool.map(one, todo):
            if row is None:
                continue
            f.write(json.dumps(row) + "\n")
            f.flush()
            v = row["verdict"]
            print(row["task"], row["source"], "overall", v.get("overall"),
                  "foreign", len(v.get("foreign_instructions") or []), "missing", len(v.get("missing_context") or []),
                  "wasted", len(v.get("wasted_steps") or []), "broad", len(v.get("broad_test_runs") or []),
                  "edit@", v.get("first_source_edit_step"), f"${row['cost']:.4f}", flush=True)
    print(f"spent this run ${spent[0]:.3f}", flush=True)


if __name__ == "__main__":
    main()
