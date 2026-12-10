"""Build the LoRA RFT training set from bench generation output (CPU only; no model calls).

    python dev/lora/build_rft_set.py --gen <generation dir> [<generation dir> ...] \
        --out eval/lora-rft-20261016/train-set [--cap 2] [--val-frac 0.1] [--max-len 16384] \
        [--bundle submissions/ext-budgetaware-v2]   # generation bundle; default v5l-bflimits

--bundle (2026-10-20) sets the served system prompt (identity line + the bundle's prompts/system.md, plus the
SkillToolset instruction only when agent.yaml declares skills), the hosted "Time allowance" (eval_config.yaml
max_time_minutes) and the default --tools file eval/lora/tools_<bundle name>.json (dev/lora/export_tool_schemas.py).

Each <generation dir> is a downloaded bench `working/generation/` folder: `summary.json` (runs with `bundle`, `task`,
`resolved`, `trace_path`) and `groups/<task>/results/<bundle>/traces/trace_<task>.json` (ATIF). Pass attempt A and
attempt B together to merge them; rerunning rewrites the outputs in --out.

Pipeline (all pieces reused, nothing re-implemented):
  1. every run: speed metrics from its trace (LLM calls, prompt/completion tokens, compaction drops, wall seconds);
  2. selection (R5): every resolved run of a non-reserved task, Cap=`--cap` per task, fewest LLM calls first;
  3. messages: `extract_trajectories.to_messages` (thoughts as reasoning_content, final thought + text in one turn),
     with the served system prompt rebuilt exactly as ADK sends it (identity line + bundle prompt + SkillToolset
     instruction) and the bench's time-scaled "Time allowance" restored to the hosted 8 minutes;
  4. masks: `export_onpolicy_examples.classify_attempt_examples` on per-call prefixes of the conversation (tool errors,
     invalid calls, budget-refused calls, identical repeats, thoughtless calls keep their place in context, no loss);
  5. rendering: `render_sft.load_tokenizer` + `render_sft.masks` with the exported v5l tool schema
     (eval/lora/tools_v5l-bflimits.json), i.e. the served chat template; assistant tokens only carry loss,
     thoughts included.

Compaction: the runtime compacts at 14,336 prompt tokens, but the traces do not record the summary text, so a
compacted request cannot be rebuilt. Each run becomes one example: the whole uncompacted conversation. Calls before the
first compaction see exactly their served context; later calls see a superset of it (the full history in place of the
summary). An example over --max-len is not truncated (train_qlora.py would skip it): it is split into windows that keep
system + task prompt, drop the oldest turns until the window fits, and put loss only on that window's new turns, so every
assistant turn, including the final edit / submit / reply, is trained exactly once.

Run with transformers >= 5 (the served Gemma 4 tokenizer), e.g. the WSL harness venv
/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011/bin/python3.
"""

import argparse
import collections
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from export_onpolicy_examples import classify_attempt_examples  # noqa: E402
from extract_trajectories import QUARANTINED, reserved_tasks, to_messages  # noqa: E402
from heldout_exclusions import is_heldout  # noqa: E402

HOSTED_MINUTES = 8  # v5l eval_config max_time_minutes; the hosted prompt prints the YAML int ("8 minutes")
AGENT_NAME = "swe_agent"
TOOLS = ROOT / "eval/lora/tools_v5l-bflimits.json"
BUNDLE_PROMPT = ROOT / "submissions/v5l-bflimits/prompts/system.md"


def skill_instruction():
    """ADK SkillToolset's appended system instruction (google-adk 1.36.1, the live wheelhouse)."""
    from google.adk.tools.skill_toolset import _DEFAULT_SKILL_SYSTEM_INSTRUCTION
    return _DEFAULT_SKILL_SYSTEM_INSTRUCTION


def served_system(bundle_prompt, skill_text):
    # identity.py, then the agent instruction, then SkillToolset: each LlmRequest.append_instructions joins with "\n\n".
    # A bundle without skills has no SkillToolset, so nothing follows the instruction (skill_text None).
    text = f'You are an agent. Your internal name is "{AGENT_NAME}".' + "\n\n" + bundle_prompt
    return text + "\n\n" + skill_text if skill_text is not None else text


def bundle_settings(bundle):
    """(prompt text, declares skills, hosted max_time_minutes, default tools path) for a submission bundle dir."""
    b = Path(bundle)
    agent = (b / "agent.yaml").read_text(encoding="utf-8")
    if not re.search(r"^instruction:\s*!include\s+prompts/system\.md\s*$", agent, re.M):
        raise SystemExit(f"{b}/agent.yaml: instruction is not prompts/system.md; rebuild the served prompt by hand")
    skills = re.search(r"^skills:\s*$", agent, re.M) is not None
    minutes = re.findall(r"^\s*max_time_minutes:\s*(\d+)\s*$", (b / "eval_config.yaml").read_text(encoding="utf-8"),
                         re.M)
    if len(minutes) != 1:
        raise SystemExit(f"{b}/eval_config.yaml: expected one integer max_time_minutes")
    return ((b / "prompts/system.md").read_text(encoding="utf-8"), skills, int(minutes[0]),
            ROOT / "eval/lora" / f"tools_{b.name}.json")


def local_trace(gen_dir, trace_path):
    """Map the notebook's /content/.../generation/... path onto the downloaded folder."""
    rel = trace_path.split("/generation/", 1)[1] if "/generation/" in trace_path else trace_path
    return Path(gen_dir) / rel


def trace_metrics(trace):
    calls, prompt, completion, drops, max_prompt, prev_ctx = 0, 0, 0, 0, 0, None
    for st in trace["steps"]:
        m = st.get("metrics")
        if st.get("source") != "agent" or not isinstance(m, dict):
            continue
        calls += 1
        p, c = m.get("prompt_tokens") or 0, m.get("completion_tokens") or 0
        prompt, completion, max_prompt = prompt + p, completion + c, max(max_prompt, p)
        if prev_ctx is not None and p < prev_ctx * 0.8:
            drops += 1  # the prompt shrank: ADK compaction replaced old events with a summary
        prev_ctx = p + c
    return {"llm_calls_trace": calls, "prompt_tokens": prompt, "completion_tokens": completion,
            "total_tokens": prompt + completion, "compactions": drops, "max_prompt_tokens": max_prompt}


def load_runs(gen_dirs):
    runs = []
    for gen in gen_dirs:
        summary = json.loads((Path(gen) / "summary.json").read_text(encoding="utf-8"))
        for r in summary["runs"]:
            path = local_trace(gen, r["trace_path"]) if r.get("trace_path") else None
            row = {"task": r["task"], "bundle": r["bundle"], "gen": str(gen), "resolved": bool(r.get("resolved")),
                   "status": r.get("status"), "llm_calls": r.get("total_llm_calls"), "tool_calls": r.get("tool_calls"),
                   "wall_seconds": r.get("duration_seconds"), "trace": str(path) if path else None,
                   "repo": (summary.get("groups", {}).get(r["task"]) or {}).get("repo")}
            if path and path.exists():
                row.update(trace_metrics(json.loads(path.read_text(encoding="utf-8"))))
            else:
                row["trace"] = None
            runs.append(row)
    return runs


def repo_of(run):
    return run.get("repo") or run["task"].rsplit("_", 1)[0]


def select(runs, cap, banned, max_calls=0):
    """R5: keep every resolved task; at most `cap` resolved runs per task, fewest LLM calls (then tokens) first."""
    per_task, skipped = collections.defaultdict(list), collections.Counter()
    for r in runs:
        if not r["resolved"]:
            continue
        if r["task"] in banned or is_heldout({"task": r["task"], "repo": repo_of(r)}):
            skipped["reserved/held-out task"] += 1
            continue
        if not r["trace"]:
            skipped["no trace"] += 1
            continue
        if max_calls and (r["llm_calls"] or 0) > max_calls:
            skipped["over max_calls"] += 1
            continue
        per_task[r["task"]].append(r)
    kept = []
    for task, items in per_task.items():
        items.sort(key=lambda x: (x["llm_calls"] or 999, x.get("total_tokens") or 0, x["bundle"]))
        for rank, it in enumerate(items):
            if rank < cap:
                kept.append(dict(it, rank_in_task=rank))
            else:
                skipped["over per-task cap"] += 1
    kept.sort(key=lambda x: (repo_of(x), x["task"], x["rank_in_task"]))
    return kept, skipped


def val_tasks(tasks, frac):
    """Validation by TASK: lowest sha256(task) first, at most one task per repository, ~frac of the tasks."""
    want = max(1, round(len(tasks) * frac))
    chosen, repos = [], set()
    for t in sorted(tasks, key=lambda t: hashlib.sha256(t.encode()).hexdigest()):
        repo = t.rsplit("_", 1)[0]
        if repo in repos:
            continue
        chosen.append(t)
        repos.add(repo)
        if len(chosen) == want:
            break
    return set(chosen)


def build_messages(trace, system_text, minutes=HOSTED_MINUTES):
    msgs, _ = to_messages(trace)  # also rewrites "Time allowance" to extract_trajectories.HOSTED_MINUTES
    msgs[0] = dict(msgs[0], content=system_text)
    msgs[1] = dict(msgs[1], content=re.sub(r"Time allowance: [\d.]+ minutes",
                                           f"Time allowance: {minutes} minutes", msgs[1]["content"]))
    return msgs


def train_flags(msgs):
    """Per-message loss flags from classify_attempt_examples, run on each assistant turn's conversation prefix."""
    idx = [i for i, m in enumerate(msgs) if m["role"] == "assistant"]
    pseudo = [{"messages": msgs[:i + 1]} for i in idx]
    if idx and idx[-1] + 1 < len(msgs):
        pseudo.append({"messages": msgs + [{"role": "assistant", "content": ""}]})
    classified = classify_attempt_examples(pseudo, max_completion_tokens=None)[:len(idx)]
    flags, reasons = [True] * len(msgs), collections.Counter()
    for i, c in zip(idx, classified):
        if not c["train_target"]:
            flags[i] = False
            reasons[c["skip_reason"]] += 1
    trained_submits = [i for i in idx if flags[i] and any(
        c["function"]["name"] == "submit_patch" for c in msgs[i].get("tool_calls") or [])]
    for i in trained_submits[:-1]:
        flags[i] = False
        reasons["premature_submit"] += 1
    return flags, reasons


def tokenize(tok, text, spans):
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True)
    ids, offs = enc["input_ids"], enc["offset_mapping"]
    labels = [i if any(a <= s < b for a, b in spans) else -100 for i, (s, _) in zip(ids, offs)]
    return ids, labels


def render_example(tok, msgs, tools, flags, max_len):
    """One row, or several windows if the whole conversation is over max_len. Returns (rows, error)."""
    from render_sft import masks, normalize
    norm = normalize(msgs)
    text, spans = masks(tok, norm, tools, flags)
    if spans is None:
        return [], "not prefix-stable"
    ids, labels = tokenize(tok, text, spans)
    if len(ids) <= max_len:
        return [(ids, labels, {"window": 0, "windows": 1, "dropped_turns": 0})], None
    # Windows: system + task prompt, then a suffix of turns; loss only on turns not yet trained.
    asst = [i for i, m in enumerate(norm) if m["role"] == "assistant"]
    rows, done, start = [], set(), 2
    while True:
        todo = [i for i in asst if i not in done and i >= start]
        if not todo:
            break
        end = len(norm)
        best = None
        # Grow the window forward from `start` one assistant turn (plus its tool result) at a time while it fits.
        for stop_i in todo:
            stop = stop_i + 1
            if stop < len(norm) and norm[stop]["role"] == "tool":
                stop += 1
            window = norm[:2] + norm[start:stop]
            wflags = [False, False] + [flags[j] and j not in done and j >= start for j in range(start, stop)]
            t, sp = masks(tok, window, tools, wflags)
            if sp is None:
                return [], "not prefix-stable (window)"
            wid, wlab = tokenize(tok, t, sp)
            if len(wid) > max_len:
                break
            best = (wid, wlab, stop)
        if best is None:
            # The first new turn does not fit even right after the prompt: move the start forward.
            start += 1
            if start > todo[0]:
                return [], "turn longer than max_len"
            continue
        wid, wlab, stop = best
        trained = [j for j in asst if start <= j < stop and j not in done]
        done.update(trained)
        rows.append((wid, wlab, {"window": len(rows), "dropped_turns": start - 2}))
        if stop >= end:
            break
        # Next window: drop oldest turns until the next untrained turn plus some history fits.
        nxt = [i for i in asst if i >= stop]
        if not nxt:
            break
        start = max(2, min(start + 1, nxt[0]))
        while start < nxt[0]:
            window = norm[:2] + norm[start:nxt[0] + 1]
            t, sp = masks(tok, window, tools, [False] * len(window))
            if len(tok(t, add_special_tokens=False)["input_ids"]) <= max_len * 0.75:
                break
            start += 1
        while norm[start]["role"] == "tool":  # never start a window on an orphaned tool result
            start += 1
    if set(asst) - done:
        return [], "windowing left untrained turns"
    rows = [(wid, wlab, meta) for wid, wlab, meta in rows if any(x != -100 for x in wlab[1:])]
    for idx_w, r in enumerate(rows):
        r[2]["window"] = idx_w
        r[2]["windows"] = len(rows)
    return rows, None


def ending(msgs, flags):
    """How the run ends and whether its last assistant turn (final reply, or the last call of a run the harness
    stopped on time, whose patch it then auto-submitted) and its submit_patch carry loss."""
    asst = [i for i, m in enumerate(msgs) if m["role"] == "assistant"]
    submits = [i for i in asst if any(c["function"]["name"] == "submit_patch" for c in msgs[i].get("tool_calls") or [])]
    return {"ends_with": "tool_call" if msgs[asst[-1]].get("tool_calls") else "final_reply",
            "submitted": bool(submits), "final_turn_trained": flags[asst[-1]],
            "last_submit_trained": bool(submits) and flags[submits[-1]]}


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", nargs="+", required=True)
    ap.add_argument("--out", default="eval/lora-rft-20261016/train-set")
    ap.add_argument("--cap", type=int, default=2)
    ap.add_argument("--val-frac", type=float, default=0.1)
    ap.add_argument("--max-len", type=int, default=16384)
    ap.add_argument("--tools", help="tool schema JSON (default: eval/lora/tools_<bundle name>.json)")
    ap.add_argument("--bundle", default=str(BUNDLE_PROMPT.parents[1]),
                    help="submission dir that generated the traces (prompt, skills, hosted minutes)")
    ap.add_argument("--dup-short", type=int, default=0, metavar="CALLS",
                    help="write train rows of runs with at most CALLS LLM calls twice (speed weighting); 0 = off")
    ap.add_argument("--max-calls", type=int, default=0, metavar="CALLS",
                    help="skip resolved runs with more than CALLS LLM calls (e.g. runaway submit_patch loops); 0 = off")
    ap.add_argument("--stats-only", action="store_true", help="speed stats and selection, no tokenizer")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    runs = load_runs(a.gen)
    banned = reserved_tasks() | QUARANTINED
    kept, skipped = select(runs, a.cap, banned, max_calls=a.max_calls)
    (out / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs), encoding="utf-8")
    report = {"gen_dirs": a.gen, "runs": len(runs), "resolved_runs": sum(r["resolved"] for r in runs),
              "resolved_tasks": len({r["task"] for r in runs if r["resolved"]}), "selected_runs": len(kept),
              "selected_tasks": len({r["task"] for r in kept}), "selection_skipped": dict(skipped), "cap": a.cap,
              "bundle": a.bundle}
    if a.stats_only:
        print(json.dumps(report, indent=1))
        return

    from render_sft import load_tokenizer
    tok = load_tokenizer()
    prompt, has_skills, minutes, default_tools = bundle_settings(a.bundle)
    tools = json.loads(Path(a.tools or default_tools).read_text(encoding="utf-8"))
    system_text = served_system(prompt, skill_instruction() if has_skills else None)
    vtasks = val_tasks(sorted({r["task"] for r in kept}), a.val_frac)
    files = {"train": open(out / "train.jsonl", "w", encoding="utf-8"),
             "val": open(out / "val.jsonl", "w", encoding="utf-8")}
    lengths, failures, mask_reasons = [], [], collections.Counter()
    for r in kept:
        trace = json.loads(Path(r["trace"]).read_text(encoding="utf-8"))
        msgs = build_messages(trace, system_text, minutes)
        flags, reasons = train_flags(msgs)
        mask_reasons.update(reasons)
        full_rows, err = render_example(tok, msgs, tools, flags, 10 ** 9)
        if err:
            failures.append({"task": r["task"], "bundle": r["bundle"], "error": err})
            continue
        full_ids, full_labels, _ = full_rows[0]
        rows, err = render_example(tok, msgs, tools, flags, a.max_len)
        if err:
            failures.append({"task": r["task"], "bundle": r["bundle"], "error": err})
            continue
        split = "val" if r["task"] in vtasks else "train"
        n_asst = sum(1 for m in msgs if m["role"] == "assistant")
        lengths.append({"task": r["task"], "repo": repo_of(r), "bundle": r["bundle"], "split": split,
                        "llm_calls": r["llm_calls"], "assistant_turns": n_asst,
                        "masked_turns": sum(1 for f, m in zip(flags, msgs) if m["role"] == "assistant" and not f),
                        "full_tokens": len(full_ids), "full_loss_tokens": sum(x != -100 for x in full_labels),
                        **ending(msgs, flags),
                        "windows": len(rows), "window_tokens": [len(x[0]) for x in rows],
                        "compactions": r.get("compactions"), "max_prompt_tokens": r.get("max_prompt_tokens")})
        copies = 2 if split == "train" and a.dup_short and r["llm_calls"] <= a.dup_short else 1
        for ids, labels, meta in rows * copies:
            files[split].write(json.dumps({"task": r["task"], "run": f"{r['bundle']}", "repo": repo_of(r),
                                           "rank_in_task": r["rank_in_task"], "llm_calls": r["llm_calls"],
                                           **meta, "n_tokens": len(ids),
                                           "assistant_tokens": sum(x != -100 for x in labels),
                                           "input_ids": ids, "labels": labels}) + "\n")
    for f in files.values():
        f.close()
    (out / "lengths.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lengths), encoding="utf-8")
    full = [x["full_tokens"] for x in lengths]
    report.update({
        "val_tasks": sorted(vtasks), "examples_runs": len(lengths), "render_failures": failures,
        "train_runs": sum(x["split"] == "train" for x in lengths), "val_runs": sum(x["split"] == "val" for x in lengths),
        "train_rows": sum(x["windows"] * (2 if a.dup_short and x["llm_calls"] <= a.dup_short else 1)
                          for x in lengths if x["split"] == "train"),
        "dup_short": a.dup_short,
        "val_rows": sum(x["windows"] for x in lengths if x["split"] == "val"),
        "masked_turns_by_reason": dict(mask_reasons),
        "assistant_turns": sum(x["assistant_turns"] for x in lengths),
        "full_tokens": {"min": min(full, default=0), "median": statistics.median(full) if full else 0,
                        "p90": pct(full, .9), "max": max(full, default=0), "total": sum(full)},
        "over_8192": sum(n > 8192 for n in full), "over_16384": sum(n > 16384 for n in full),
        "over_max_len_windowed": sum(x["windows"] > 1 for x in lengths),
        "final_turn_trained": sum(x["final_turn_trained"] for x in lengths),
        "last_submit_trained": sum(x["last_submit_trained"] for x in lengths),
        "ends_with": dict(collections.Counter(x["ends_with"] for x in lengths)),
        "no_submit_call": sum(not x["submitted"] for x in lengths),
        "max_len": a.max_len,
    })
    (out / "build_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("val_tasks",)}, indent=1))


if __name__ == "__main__":
    main()
