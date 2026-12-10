"""Per-bundle mechanism stats from traces: first-edit timing, failure class, edit failures.

Works on local dev-loop runs (eval/dev-loop/<run>) and Kaggle bench runs (eval/kaggle-bench/<run>).
Usage: python dev/loop/trace_stats.py <run dir> [<run dir> ...]

First edit = first edit_file call, or write_file to a non-scratch path (repro/test/debug/tmp scripts
don't count; the 2026-10-08 hosted numbers below used the older any-write definition). Hosted budgetfit-family baseline (2026-10-08, 80 runs):
first edit by call 6 passes 17/34, calls 7-12 8/23, call 13+ 1/21.
"""

import collections
import glob
import json
import os
import re
import sys


def trace_rows(run_dir):
    """Yield (bundle, task, resolved, error, trace_path) for every graded task in a run directory."""
    summary = os.path.join(run_dir, "bench", "summary.json")
    if os.path.exists(summary):
        base = os.path.dirname(summary)
        for r in json.load(open(summary, encoding="utf-8"))["runs"]:
            if "skipped" in r:
                continue
            yield (r["bundle"], r["task"], bool(r.get("resolved")), str(r.get("error_message") or r.get("exception") or ""),
                   os.path.join(base, "results", r["bundle"], "traces", f"trace_{r['task']}.json"))
        return
    bundle = os.path.basename(run_dir.rstrip("/\\"))
    for results in glob.glob(os.path.join(run_dir, "*", "task_results.jsonl")):
        repo_dir = os.path.dirname(results)
        for line in open(results, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                yield (bundle, r["instance_id"], bool(r.get("resolved")), str(r.get("error") or ""),
                       os.path.join(repo_dir, "traces", f"trace_{r['instance_id']}.json"))


def calls_of(trace_path):
    """Return [(function_name, arguments, observation_status, observation_text)] for a trace."""
    if not os.path.exists(trace_path):
        return None
    out = []
    for step in json.load(open(trace_path, encoding="utf-8"))["steps"]:
        obs = (step.get("observation") or {}).get("content", "")
        try:
            status = json.loads(obs).get("status")
        except (ValueError, AttributeError):
            status = None
        for tc in step.get("tool_calls") or []:
            out.append((tc["function_name"], tc.get("arguments") or {}, status, obs))
    return out


SCRATCH = re.compile(r"(^|/)(repro|reproduce|debug|scratch|tmp|test_)[^/]*$|^/tmp/|(^|/)tests?/")


def is_source_edit(name, args):
    if name == "edit_file":
        return True
    return name == "write_file" and not SCRATCH.search(str(args.get("filepath", "")))


SKILL_TOOLS = ("list_skills", "load_skill", "load_skill_resource", "run_skill_script")


def verdict_of(obs):
    """verify-fix verdict from a run_skill_script observation (its stdout is one JSON object)."""
    m = re.search(r'verdict\\*"\s*:\s*\\*"(\w+)', obs or "")
    return m.group(1) if m else "unparsed"


def bucket(first_edit):
    if first_edit is None:
        return "none"
    return "1-6" if first_edit <= 6 else "7-12" if first_edit <= 12 else "13+"


def main():
    stats = collections.defaultdict(lambda: {"n": 0, "pass": 0, "fe": collections.defaultdict(lambda: [0, 0]),
                                             "end": collections.Counter(), "edit": [0, 0], "calls": 0, "graph": 0,
                                             "skill": collections.Counter(), "last_verdict": collections.defaultdict(lambda: [0, 0]),
                                             "repo": {}})
    for run_dir in sys.argv[1:]:
        for bundle, task, resolved, error, trace in trace_rows(run_dir):
            calls = calls_of(trace)
            s = stats[bundle]
            s["n"] += 1
            s["pass"] += resolved
            repo = s["repo"].setdefault(task.split("_")[0], [0, 0])
            repo[0] += resolved
            repo[1] += 1
            if calls is None:
                s["end"]["no trace"] += 1
                continue
            names = [c[0] for c in calls]
            first_edit = next((i + 1 for i, (n, a, *_) in enumerate(calls) if is_source_edit(n, a)), None)
            b = s["fe"][bucket(first_edit)]
            b[0] += resolved
            b[1] += 1
            s["calls"] += len(calls)
            s["graph"] += sum(n in ("search_similar_code", "get_code_neighbors", "get_code_subgraph") for n in names)
            verdicts = [verdict_of(obs) for n, _, _, obs in calls if n == "run_skill_script"]
            if any(n in SKILL_TOOLS for n in names):
                s["skill"]["runs using skills"] += 1
                s["skill"].update(n for n in names if n in SKILL_TOOLS)
                s["skill"].update(f"verdict {v}" for v in verdicts)
                lv = s["last_verdict"][verdicts[-1] if verdicts else "none"]
                lv[0] += resolved
                lv[1] += 1
            for n, args, status, _ in calls:
                if n == "edit_file":
                    s["edit"][1] += 1
                    s["edit"][0] += status not in (None, "ok")
            if resolved:
                end = "PASS"
            elif not calls:
                end = "0 tool calls"
            elif "timeout" in error.lower():
                end = "time cap"
            elif "tool call" in error.lower() or len(calls) >= 28:
                end = "28+ calls (tool cap for budgetfit)"
            elif "submit_patch" not in names:
                end = "no submit"
            else:
                end = "wrong patch"
            s["end"][end] += 1
    for bundle, s in sorted(stats.items()):
        fe = "  ".join(f"{k}: {s['fe'][k][0]}/{s['fe'][k][1]}" for k in ("1-6", "7-12", "13+", "none") if s["fe"][k][1])
        print(f"{bundle}: {s['pass']}/{s['n']} resolved; mean calls {s['calls'] / max(s['n'], 1):.1f}; "
              f"graph calls {s['graph']}; edit_file failures {s['edit'][0]}/{s['edit'][1]}")
        print("  per repo   " + "  ".join(f"{r}: {v[0]}/{v[1]}" for r, v in sorted(s["repo"].items()))
              + "   (hidden test repos differ: a variant should not hurt either repo)")
        print(f"  first edit -> pass/total   {fe}")
        print(f"  end reason   {dict(s['end'].most_common())}")
        if s["skill"]:
            lv = "  ".join(f"{k}: {v[0]}/{v[1]}" for k, v in sorted(s["last_verdict"].items()))
            print(f"  skills       {dict(s['skill'].most_common())}")
            print(f"  last verify-fix verdict -> pass/total   {lv}")


if __name__ == "__main__":
    main()
