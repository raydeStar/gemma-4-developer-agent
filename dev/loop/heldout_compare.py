"""Compare two local runs on the held-out set (or any task set) on outcome and localization speed (CPU only).

    python dev/loop/heldout_compare.py <run label or dir A> <run label or dir B>
    e.g. python dev/loop/heldout_compare.py ts25-heldout-v4-r1 ts25-heldout-locate-r1

On unfamiliar repositories v4 mostly fails by never getting to an edit (2026-10-11 held-out baseline: 21 of 42 runs
made no edit, 26 timed out), so pass counts alone are too small to separate bundles. This prints, per arm and per
repository: resolved, timeouts, runs with no edit, and for runs that edited, the tool-call index and seconds of the
first edit_file/write_file; plus rejected edit calls and spirals (>= 3 identical consecutive calls). Then the paired
resolved wins/losses with an exact sign test.
"""

import collections
import glob
import json
import os
import statistics
import sys
from math import comb

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run_dir(arg):
    if os.path.isdir(arg):
        return arg
    hits = sorted(glob.glob(os.path.join(ROOT, "eval/dev-loop", f"*-{arg}")))
    if not hits:
        raise SystemExit(f"no run directory for {arg}")
    return hits[-1]


def load(d):
    results = {}
    for f in glob.glob(os.path.join(d, "**/task_results.jsonl"), recursive=True):
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            results[r["instance_id"]] = r
    traces = {}
    for f in glob.glob(os.path.join(d, "**/traces/trace_*.json"), recursive=True):
        traces[os.path.basename(f)[len("trace_"):-len(".json")]] = json.load(open(f, encoding="utf-8"))
    return results, traces


def trace_stats(t):
    calls, first_edit_idx, first_edit_s, rejected, spiral_calls = 0, None, None, 0, 0
    start, prev, run = None, None, 0
    for s in t.get("steps", []):
        ts = (s.get("extra") or {}).get("timestamp")
        if start is None and ts:
            start = ts
        for tc in s.get("tool_calls") or []:
            calls += 1
            name = tc["function_name"]
            key = (name, json.dumps(tc.get("arguments"), sort_keys=True))
            run = run + 1 if key == prev else 1
            prev = key
            if run >= 3:
                spiral_calls += 1
            obs = str((s.get("observation") or {}).get("content", ""))
            if name in ("edit_file", "write_file"):
                if "mandatory input parameters are not present" in obs or '"status": "error"' in obs:
                    rejected += 1
                elif first_edit_idx is None:
                    first_edit_idx = calls
                    cts = (tc.get("extra") or {}).get("timestamp")
                    if cts and start:
                        first_edit_s = cts - start
    return {"calls": calls, "first_edit_idx": first_edit_idx, "first_edit_s": first_edit_s,
            "rejected_edits": rejected, "spiral_calls": spiral_calls}


def summarize(name, results, traces, tasks):
    groups = collections.defaultdict(list)
    for t in tasks:
        groups[t.split("_")[0]].append(t)
    print(f"\n== {name}")
    print(f"{'repo':12s} {'n':>3s} {'resolved':>8s} {'timeout':>7s} {'no-edit':>7s} {'edit@call':>9s} {'edit@s':>7s} "
          f"{'rej.edits':>9s} {'spiral':>6s}")
    for repo in sorted(groups) + ["ALL"]:
        ids = tasks if repo == "ALL" else groups[repo]
        rs = [results[t] for t in ids]
        st = [trace_stats(traces[t]) if t in traces else None for t in ids]
        edited = [x for x in st if x and x["first_edit_idx"]]
        idx = statistics.median(x["first_edit_idx"] for x in edited) if edited else float("nan")
        secs = [x["first_edit_s"] for x in edited if x["first_edit_s"] is not None]
        print(f"{repo:12s} {len(ids):3d} {sum(bool(r.get('resolved')) for r in rs):8d} "
              f"{sum('timeout' in str(r.get('error')) for r in rs):7d} "
              f"{sum((r.get('agent_patch_size') or 0) == 0 for r in rs):7d} {idx:9.1f} "
              f"{(statistics.median(secs) if secs else float('nan')):7.0f} "
              f"{sum(x['rejected_edits'] for x in st if x):9d} {sum(x['spiral_calls'] for x in st if x):6d}")


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    da, db = run_dir(sys.argv[1]), run_dir(sys.argv[2])
    (ra, ta), (rb, tb) = load(da), load(db)
    tasks = sorted(set(ra) & set(rb))
    print(f"A = {da}\nB = {db}\npaired tasks: {len(tasks)} (A has {len(ra)}, B has {len(rb)})")
    summarize("A", ra, ta, tasks)
    summarize("B", rb, tb, tasks)
    w = sorted(t for t in tasks if rb[t].get("resolved") and not ra[t].get("resolved"))
    l = sorted(t for t in tasks if ra[t].get("resolved") and not rb[t].get("resolved"))
    n = len(w) + len(l)
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(len(w), len(l)) + 1)) / 2 ** n) if n else 1.0
    print(f"\nB wins {len(w)} {w}\nB losses {len(l)} {l}\nsign test p={p:.3f}")


if __name__ == "__main__":
    main()
