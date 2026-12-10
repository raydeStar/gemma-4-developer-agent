"""Render trajectory examples exactly as the hosted vLLM server would, with assistant-token loss masks (CPU only).

Input: eval/lora/trajectories.jsonl (dev/lora/extract_trajectories.py) and eval/lora/tools_<bundle>.json
(dev/lora/export_tool_schemas.py). Rendering uses the local official tokenizer and chat template
(official/model/weights-v2/{tokenizer.json,tokenizer_config.json,chat_template.jinja}) through
`apply_chat_template(messages, tools=..., add_generation_prompt=False)`, the same call vLLM's chat endpoint makes.

Loss mask: an assistant message's tokens are the difference between rendering the conversation up to that message
and up to just before it (the template is prefix-stable for this conversation shape; any example where it is not
is reported and skipped). System, user and tool-result tokens are context only.

Run in the 0213 harness venv:
    python dev/lora/render_sft.py [--in eval/lora/trajectories.jsonl] [--max-tokens 32768] [--out eval/lora/rendered.jsonl]
Output per line: {"task", "run", "n_tokens", "input_ids", "labels" (-100 = no loss), "assistant_tokens"}.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "official/model/weights-v2"
REFUSED_KEYS = ("patch", "test_patch")  # never train on reference or test patches
GEN_HEADER = "<|turn>model\n"


def load_tokenizer():
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    tpl = (MODEL / "chat_template.jinja").read_text(encoding="utf-8")
    # The official prompt template gates reasoning_content on message.get('tool_calls') because during live generation
    # the final reply has not been emitted yet. For full-trajectory SFT rendering, the final assistant turn (loop.last)
    # also carries reasoning_content generated before the final summary.
    tpl = tpl.replace(
        "if thinking_text and loop.index0 > ns_turn.last_user_idx and message.get('tool_calls')",
        "if thinking_text and loop.index0 > ns_turn.last_user_idx and (message.get('tool_calls') or loop.last)",
    )
    tok.chat_template = tpl
    return tok


def tools_for(example):
    """Tool list of the bundle family that produced the trajectory (skill tools only if it used them)."""
    used = {c["function"]["name"] for m in example["messages"] for c in m.get("tool_calls", [])}
    name = "bf-verifyskill4" if used & {"run_skill_script", "list_skills", "load_skill"} else "bf-tools36"
    return json.loads((ROOT / f"eval/lora/tools_{name}.json").read_text(encoding="utf-8"))


def render(tok, messages, tools, enable_thinking=True):
    return tok.apply_chat_template(
        messages, tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=enable_thinking
    )


def normalize(messages):
    """Template-friendly copies: tool-call arguments as dicts (the official template iterates them)."""
    out = []
    for m in messages:
        m = dict(m)
        if m.get("tool_calls"):
            calls = []
            for c in m["tool_calls"]:
                args = c["function"]["arguments"]
                calls.append({**c, "function": {**c["function"],
                                                "arguments": json.loads(args) if isinstance(args, str) else args}})
            m["tool_calls"] = calls
        if not m.get("reasoning_content"):
            m.pop("reasoning_content", None)
        m.pop("train", None)  # sanitize_sft's per-message loss flag; never rendered
        m.pop("completion_tokens", None)
        out.append(m)
    return out


THOUGHT_START, THOUGHT_END = "<|channel>", "<channel|>"


def drop_thoughts(text, spans):
    """Loss spans minus each thought block (<|channel>thought ... <channel|>), which stays in the text as context.

    v9 (2026-10-11): the v7/v8b adapters made 2-3x as many >=2000-token generations as base, carrying 56-73% of their
    output; training only on actions and answers leaves the base model's thinking length alone."""
    out = []
    for a, b in spans:
        while a < b:
            t0 = text.find(THOUGHT_START, a, b)
            if t0 == -1:
                out.append((a, b))
                break
            if t0 > a:
                out.append((a, t0))
            t1 = text.find(THOUGHT_END, t0, b)
            a = b if t1 == -1 else t1 + len(THOUGHT_END)
    return out


def masks(tok, messages, tools, train=None, thought_loss=True, enable_thinking=True):
    """(text, list of (start, end) character spans that are assistant-generated) or (text, None) if not prefix-stable.

    train: optional per-message flags; an assistant message flagged False stays in context but gets no loss span
    (sanitize_sft marks recovered failed edits this way). thought_loss=False leaves thought blocks out of the spans."""
    full = render(tok, messages, tools, enable_thinking=enable_thinking)
    spans, prev = [], ""
    for i in range(1, len(messages) + 1):
        cur = render(tok, messages[:i], tools, enable_thinking=enable_thinking)
        # Rendering a prefix may close a turn that the longer conversation continues; compare up to the common part.
        common = 0
        limit = min(len(prev), len(cur))
        while common < limit and prev[common] == cur[common]:
            common += 1
        if messages[i - 1]["role"] == "assistant" and (train is None or train[i - 1]):
            start = common
            # The "<|turn>model\n" header is the server's generation prompt, not model output.
            if cur.startswith(GEN_HEADER, start):
                start += len(GEN_HEADER)
            spans.append((start, len(cur)))
        prev = cur
    if not full.startswith(prev[:len(full)]) and prev != full:
        return full, None
    return full, spans if thought_loss else drop_thoughts(full, spans)


def selftest(tok):
    msgs = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "Fix the bug."},
            {"role": "assistant", "content": "", "reasoning_content": "THINK_SENTINEL",
             "tool_calls": [{"id": "call_1", "type": "function",
                             "function": {"name": "run_command", "arguments": {"command": "ls"}}}]},
            {"role": "tool", "tool_call_id": "call_1", "content": "README.md"},
            {"role": "assistant", "content": "Done.", "reasoning_content": "FINAL_THINK_SENTINEL"}]
    tools = json.loads((ROOT / "eval/lora/tools_bf-tools36.json").read_text(encoding="utf-8"))
    text, spans = masks(tok, msgs, tools)
    assert spans is not None, "template not prefix-stable on the self-test conversation"
    gen = "".join(text[a:b] for a, b in spans)
    checks = {"thinking header rendered": "<|turn>system\n<|think|>\n" in text,
              "thought channel rendered": "<|channel>thought" in text and "THINK_SENTINEL" in text,
              "final thought channel rendered": "<|channel>thought\nFINAL_THINK_SENTINEL\n<channel|>Done." in text,
              "tool call markup rendered": "<|tool_call>" in text,
              "tool schema rendered": "run_command" in text.split("Fix the bug.")[0],
              "reasoning is in loss span": "THINK_SENTINEL" in gen and "FINAL_THINK_SENTINEL" in gen,
              "tool call is in loss span": "<|tool_call>" in gen,
              "tool result not in loss span": "README.md" not in gen,
              "user text not in loss span": "Fix the bug." not in gen}
    # A message flagged train=False stays in the text but outside the loss spans.
    msgs2 = msgs[:2] + [dict(msgs[2], reasoning_content="UNTRAINED_SENTINEL")] + msgs[3:4] + msgs[2:]
    msgs2 = [dict(m) for m in msgs2]
    text2, spans2 = masks(tok, msgs2, tools, train=[True, True, False, True, True, True, True])
    gen2 = "".join(text2[a:b] for a, b in spans2 or [])
    checks["untrained message rendered"] = "UNTRAINED_SENTINEL" in text2
    checks["untrained message not in loss span"] = spans2 is not None and "UNTRAINED_SENTINEL" not in gen2 and "THINK_SENTINEL" in gen2
    # thought_loss=False: the thought stays in the text, out of the loss; the tool call and final text stay in it.
    text3, spans3 = masks(tok, msgs, tools, thought_loss=False)
    gen3 = "".join(text3[a:b] for a, b in spans3 or [])
    checks["no-thought-loss: thought rendered, not in loss"] = "THINK_SENTINEL" in text3 and "THINK_SENTINEL" not in gen3 \
        and "FINAL_THINK_SENTINEL" not in gen3 and THOUGHT_START not in gen3 and THOUGHT_END not in gen3
    checks["no-thought-loss: tool call and answer in loss"] = "<|tool_call>" in gen3 and "Done." in gen3
    for k, v in checks.items():
        print(f"  selftest {'OK  ' if v else 'FAIL'} {k}")
    if not all(checks.values()):
        print("--- rendered self-test conversation ---\n" + text)
        sys.exit(1)


def render_wire_example(example, tools):
    """Keep the actual engine token sequence; every newly generated token has loss.

    This path consumes export_onpolicy_examples output after byte verification.
    Past assistant messages remain prompt context. Compaction requests retain
    their actual tool-free context. No conversation or thought text is rebuilt.
    """
    from onpolicy_artifacts import canonical
    if example.get('thought_loss') is not True or not example.get('request_sha256') or not example.get('response_sha256'):
        raise ValueError('Expected a verified on-policy wire example with own-thought loss')
    if any(key in example for key in REFUSED_KEYS):
        raise ValueError('Reference patches are not training examples')
    request_tools = example['request_tools']
    if request_tools and canonical(request_tools) != canonical(tools):
        raise ValueError('Wire tools differ from the frozen deploy bundle')
    prompt, completion = example['prompt_token_ids'], example['completion_token_ids']
    if any(not isinstance(ids, list) or not ids or any(type(t) is not int or t < 0 for t in ids)
           for ids in (prompt, completion)):
        raise ValueError('Exact nonempty prompt and completion token arrays are required')
    return {'task': example['task'], 'run': example['run'], 'call_index': example['call_index'],
            'n_tokens': len(prompt) + len(completion), 'input_ids': prompt + completion,
            'labels': [-100] * len(prompt) + completion, 'assistant_tokens': len(completion),
            'request_sha256': example['request_sha256'], 'response_sha256': example['response_sha256'],
            'representation': 'EXACT_ENGINE_TOKEN_IDS', 'thought_loss': True}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="eval/lora/trajectories.jsonl")
    ap.add_argument("--out", default="eval/lora/rendered.jsonl")
    ap.add_argument("--max-tokens", type=int, default=32768)
    ap.add_argument("--max-completion-tokens", type=int, default=0,
                    help="optional per-step completion token cap in --on-policy-wire mode (e.g. 2048)")
    ap.add_argument("--selftest-only", action="store_true")
    ap.add_argument("--no-thought-loss", action="store_true", help="keep thoughts as context only (v9)")
    ap.add_argument("--tools", type=Path, help="exact exported deploy-bundle tool schema; required by the new on-policy lane")
    ap.add_argument("--on-policy-wire", action="store_true", help="use byte-verified exact engine token arrays, including own thoughts")
    a = ap.parse_args()
    if a.on_policy_wire:
        if not a.tools or a.no_thought_loss or a.selftest_only:
            raise SystemExit('Wire rendering requires frozen tools and own-thought loss')
        tools = json.loads(a.tools.read_text(encoding='utf-8'))
        if not isinstance(tools, list) or not tools:
            raise SystemExit('Wire rendering requires nonempty frozen deploy tools')
        counts = {'observed_requests': 0, 'rendered_requests': 0, 'skipped_untrained': 0,
                  'over_max': [], 'over_max_completion': [], 'assistant_tokens': 0}
        with open(ROOT / a.out, 'x', encoding='utf-8') as out:
            for line in open(ROOT / a.inp, encoding='utf-8'):
                raw_example = json.loads(line)
                counts['observed_requests'] += 1
                if raw_example.get('train_target', True) is False:
                    counts['skipped_untrained'] += 1
                    continue
                row = render_wire_example(raw_example, tools)
                if row['n_tokens'] > a.max_tokens:
                    counts['over_max'].append({'task': row['task'], 'run': row['run'], 'call_index': row['call_index'], 'tokens': row['n_tokens']})
                    continue
                if a.max_completion_tokens and row['assistant_tokens'] > a.max_completion_tokens:
                    counts['over_max_completion'].append({'task': row['task'], 'run': row['run'], 'call_index': row['call_index'], 'completion_tokens': row['assistant_tokens']})
                    continue
                out.write(json.dumps(row) + '\n')
                counts['rendered_requests'] += 1
                counts['assistant_tokens'] += row['assistant_tokens']
        print(json.dumps(counts, indent=2))
        return
    tok = load_tokenizer()
    selftest(tok)
    if a.selftest_only:
        return
    explicit_tools = json.loads(a.tools.read_text(encoding="utf-8")) if a.tools else None
    if explicit_tools is not None and (not isinstance(explicit_tools, list) or not explicit_tools):
        raise SystemExit("explicit deploy-bundle tools must be a nonempty list")
    stats = {"examples": 0, "rendered": 0, "over_max": [], "not_prefix_stable": [], "tokens": [], "assistant_tokens": 0}
    with open(ROOT / a.out, "w", encoding="utf-8") as out:
        for line in open(ROOT / a.inp, encoding="utf-8"):
            ex = json.loads(line)
            if any(k in ex for k in REFUSED_KEYS):
                raise SystemExit("refusing a record that carries patch/test_patch fields")
            stats["examples"] += 1
            train = [m.get("train", True) is not False for m in ex["messages"]]
            msgs = normalize(ex["messages"])
            text, spans = masks(tok, msgs, explicit_tools if explicit_tools is not None else tools_for(ex), train, thought_loss=not a.no_thought_loss)
            if spans is None:
                stats["not_prefix_stable"].append(ex["task"])
                continue
            enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
            ids, offs = enc["input_ids"], enc["offset_mapping"]
            labels = [i if any(a0 <= s < b0 for a0, b0 in spans) else -100 for i, (s, _) in zip(ids, offs)]
            n_asst = sum(1 for x in labels if x != -100)
            if len(ids) > a.max_tokens:
                stats["over_max"].append((ex["task"], len(ids)))
                continue
            stats["rendered"] += 1
            stats["tokens"].append(len(ids))
            stats["assistant_tokens"] += n_asst
            out.write(json.dumps({"task": ex["task"], "run": ex["run"], "n_tokens": len(ids), "input_ids": ids,
                                  "labels": labels, "assistant_tokens": n_asst}) + "\n")
    t = sorted(stats["tokens"])
    print(json.dumps({"examples": stats["examples"], "rendered_within_max": stats["rendered"],
                      "over_max": stats["over_max"], "not_prefix_stable": stats["not_prefix_stable"],
                      "tokens_median": t[len(t) // 2] if t else 0, "tokens_p90": t[int(len(t) * .9)] if t else 0,
                      "tokens_max": t[-1] if t else 0, "total_tokens": sum(t),
                      "assistant_tokens_total": stats["assistant_tokens"],
                      "assistant_share": round(stats["assistant_tokens"] / max(sum(t), 1), 3),
                      "out": a.out}, indent=1))


if __name__ == "__main__":
    main()
