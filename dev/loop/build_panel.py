"""Build a "sometimes" task panel: tasks whose outcome varies across exact-engine and Kaggle-AI runs.

    python dev/loop/build_panel.py [--size 40] [--out dev/loop/panels/sometimes.txt]

Tasks that always pass or always fail cannot tell two bundles apart in a paired comparison; tasks that sometimes pass
can. Sources: every Kaggle GPU bench summary under eval/kaggle-bench/2026* (exact engine; all bundles except LoRA
arms, which are a different model) and the Kaggle AI run result files eval/kaggle-ai/run*_results_*.txt (per-task
P/F lines). Excluded and reserved tasks (experiments/process-v1/policy.json, the experiment split's confirmation and
sentinel sets) never enter a panel. Ranks tasks by how close their pass rate is to 50% (needs >= 2 observations),
breaking ties by more observations; prints the per-task record and writes the task ids.
"""

import argparse
import collections
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def blocked():
    policy = json.load(open(os.path.join(ROOT, "experiments/process-v1/policy.json"), encoding="utf-8"))
    split = json.load(open(os.path.join(ROOT, "official/competition/experiment-split-v1.json"), encoding="utf-8"))
    reserved = {r["instance_id"] for k in ("confirmation", "singleton_sentinel") for r in split["splits"][k]}
    return set(policy["excluded_task_ids"]) | reserved


def observations():
    obs = collections.defaultdict(list)  # task -> [(source, bundle, passed)]
    for f in sorted(glob.glob(os.path.join(ROOT, "eval/kaggle-bench/2026*/bench/summary.json"))):
        run = f.split(os.sep)[-3]
        for r in json.load(open(f, encoding="utf-8"))["runs"]:
            if "skipped" in r or r.get("bundle", "").endswith("-lora") or r.get("exception"):
                continue
            obs[r["task"]].append((run, r["bundle"], bool(r.get("resolved"))))
    for f in sorted(glob.glob(os.path.join(ROOT, "eval/kaggle-ai/run*_results_*.txt"))):
        run = os.path.basename(f)
        for line in open(f, encoding="utf-8"):
            parts = line.split()
            if len(parts) > 5 and all(re.fullmatch(r"\w+_\d+:[PF]!?", p) for p in parts[1:6]):
                bundle = parts[0]
                for p in parts[1:]:
                    m = re.fullmatch(r"(\w+_\d+):([PF])(!?)", p)
                    if m and not m.group(3):  # "!" = errored run, not an outcome
                        obs[m.group(1)].append((run, bundle, m.group(2) == "P"))
    return obs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=40)
    ap.add_argument("--out", default="dev/loop/panels/sometimes.txt")
    a = ap.parse_args()
    bad = blocked()
    obs = observations()
    rows = []
    for task, o in obs.items():
        if task in bad or len(o) < 2:
            continue
        p = sum(x[2] for x in o) / len(o)
        if 0 < p < 1:
            rows.append((abs(p - 0.5), -len(o), task, p, len(o)))
    rows.sort()
    panel = rows[:a.size]
    with open(os.path.join(ROOT, a.out), "w", encoding="utf-8", newline="\n") as f:
        for r in panel:
            f.write(r[2] + "\n")
    always = sum(1 for t, o in obs.items() if t not in bad and len(o) >= 2 and len({x[2] for x in o}) == 1)
    print(f"tasks observed: {len(obs)}; mixed outcomes: {len(rows)}; never vary (>=2 obs): {always}")
    by_repo = collections.Counter(r[2].split("_")[0] for r in panel)
    print(f"panel of {len(panel)} -> {a.out}  by repo {dict(by_repo)}")
    for r in panel:
        print(f"  {r[2]:15s} pass {r[3]:.2f} over {r[4]} runs")


if __name__ == "__main__":
    main()
