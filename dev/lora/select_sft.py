"""Pick the SFT training/validation examples from cleaned sets + judge verdicts, split by task (CPU only).

    python dev/lora/select_sft.py --clean eval/lora/own_clean_v3.jsonl eval/lora/nebius_clean_v3.jsonl \
        --judgments eval/lora/judgments_v2.jsonl [--include-unjudged] [--out-prefix eval/lora/sft_v3]

Keep rule (same as iteration 2): judge `overall` >= 3 and an empty `missing_context` list. Verdicts are matched on
(task, run); the latest verdict in the judgment files wins. `overall` -1 or a missing verdict counts as unjudged:
excluded unless --include-unjudged (then kept, and listed in the manifest so they can be judged later).

Split (never the same task in train and validation):
  - own Gemma data: tasks in dev/loop/panels/coinflip8.txt go to validation (so a trained adapter can be tested
    locally on tasks it never saw); the rest train
  - public data (nebius:, scale: runs): whole repositories are held out (every --val-repo-every'th repository in sorted order)
Writes <prefix>_train.jsonl, <prefix>_val.jsonl and <prefix>_manifest.json (counts, tasks, repos, excluded reasons).
"""

import argparse
import collections
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from heldout_exclusions import is_heldout

ROOT = Path(__file__).resolve().parents[2]


def is_public(ex):
    return ":" in ex["run"]  # public runs are "<source>:<id>" (nebius:, scale:); own runs never contain ":"


def repo_of(ex):
    return ex.get("repo") or (ex["task"].rsplit("-", 1)[0] if is_public(ex) else ex["task"].rsplit("_", 1)[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", nargs="+", required=True)
    ap.add_argument("--judgments", nargs="*", default=[])
    ap.add_argument("--second-judgments", nargs="*", default=[],
                    help="verdicts from an independent second judge; when given, both judges must pass an example")
    ap.add_argument("--include-unjudged", action="store_true")
    ap.add_argument("--public-unjudged-ok", action="store_true",
                    help="admit unjudged public examples (they passed the strict deterministic filters)")
    ap.add_argument("--public-per-repo", type=int, default=0, help="cap public examples per repository (0 = none)")
    ap.add_argument("--public-max", type=int, default=0, help="cap public examples overall, shortest first (0 = none)")
    ap.add_argument("--public-max-empty-reasoning", type=float, default=0.25,
                    help="drop public examples where more than this share of tool calls has no reasoning")
    ap.add_argument("--max-per-task", type=int, default=3)
    ap.add_argument("--prefer-recovery", action="store_true",
                    help="public examples with a kept (untrained) failed edit take their repository's slot first")
    ap.add_argument("--val-repo-every", type=int, default=8)
    ap.add_argument("--out-prefix", default="eval/lora/sft_v3")
    a = ap.parse_args()

    verdicts = {}
    for path in a.judgments:
        for line in open(ROOT / path, encoding="utf-8"):
            r = json.loads(line)
            verdicts[(r["task"], r["run"])] = r["verdict"]
    verdicts2 = {}
    for path in a.second_judgments:
        for line in open(ROOT / path, encoding="utf-8"):
            r = json.loads(line)
            verdicts2[(r["task"], r["run"])] = r["verdict"]
    val_tasks = {t.strip() for t in open(ROOT / "dev/loop/panels/coinflip8.txt", encoding="utf-8") if t.strip()}

    kept, excluded, unjudged = [], collections.Counter(), []
    for path in a.clean:
        for line in open(ROOT / path, encoding="utf-8"):
            ex = json.loads(line)
            if is_heldout(ex):
                excluded["reserved heldout task"] += 1
                continue
            v = verdicts.get((ex["task"], ex["run"]))
            if not v or v.get("overall") not in (1, 2, 3, 4, 5):
                if not (a.include_unjudged or (a.public_unjudged_ok and is_public(ex))):
                    excluded["unjudged"] += 1
                    continue
                unjudged.append([ex["task"], ex["run"]])
            elif v["overall"] < 3:
                excluded[f"judge overall {v['overall']}"] += 1
                continue
            elif v.get("missing_context"):
                excluded["judge: missing context"] += 1
                continue
            if is_public(ex) and a.public_max_empty_reasoning < 1:
                steps = [x for x in ex["messages"] if x["role"] == "assistant" and x.get("tool_calls")]
                empty = sum(1 for x in steps if not (x.get("reasoning_content") or "").strip())
                if steps and empty / len(steps) > a.public_max_empty_reasoning:  # our own Gemma data: ~8% of steps
                    excluded["public: too many steps without reasoning"] += 1
                    continue
            if a.second_judgments:  # agreement filter: an independent judge from another model family must pass it too
                v2 = verdicts2.get((ex["task"], ex["run"]))
                if not v2 or v2.get("overall") not in (1, 2, 3, 4, 5):
                    excluded["second judge: no verdict"] += 1
                    continue
                if v2["overall"] < 3 or v2.get("missing_context"):
                    excluded["second judge: rejected"] += 1
                    continue
                ex["judge2_overall"] = v2["overall"]
            ex["source"] = ex["run"].split(":", 1)[0] if is_public(ex) else "own"
            ex["judge_overall"] = (v or {}).get("overall")
            kept.append(ex)

    # Per-task cap: prefer judged-higher, then fewer tool calls.
    by_task = collections.defaultdict(list)
    for ex in kept:
        by_task[ex["task"]].append(ex)
    chosen = []
    for task, items in by_task.items():
        items.sort(key=lambda e: (-((e["judge_overall"] or 0) + (e.get("judge2_overall") or 0)), e.get("tool_calls") or 99))
        chosen += items[:a.max_per_task]
        excluded["over per-task cap"] += max(0, len(items) - a.max_per_task)

    # Public pool: at most --public-per-repo per repository and --public-max overall, judged-higher then shorter first.
    if a.public_per_repo or a.public_max:
        own = [e for e in chosen if e["source"] == "own"]
        # --prefer-recovery (v8b): examples that show a failed edit and its recovery win their repository's slot first
        # (the sft_v7 adapter never saw recovery and retried stale edits; such examples are scarce).
        def recovers(e):
            return a.prefer_recovery and any(m.get("train") is False for m in e.get("messages", []))
        pub = sorted((e for e in chosen if e["source"] != "own"),
                     key=lambda e: (not recovers(e), -((e["judge_overall"] or 0) + (e.get("judge2_overall") or 0)),
                                    e.get("tool_calls") or 99, e["task"]))
        per_repo, keep = collections.Counter(), []
        for e in pub:
            if a.public_per_repo and per_repo[repo_of(e)] >= a.public_per_repo:
                excluded["over public per-repo cap"] += 1
                continue
            if a.public_max and len(keep) >= a.public_max:
                excluded["over public cap"] += 1
                continue
            per_repo[repo_of(e)] += 1
            keep.append(e)
        chosen = own + keep

    public_repos = sorted({repo_of(e) for e in chosen if e["source"] != "own"})
    val_repos = set(public_repos[::a.val_repo_every])
    train, val = [], []
    for ex in chosen:
        held = ex["task"] in val_tasks if ex["source"] == "own" else repo_of(ex) in val_repos
        (val if held else train).append(ex)
    assert not ({e["task"] for e in train} & {e["task"] for e in val}), "task leaked across the split"

    out = ROOT / a.out_prefix
    for name, rows in (("train", train), ("val", val)):
        with open(f"{out}_{name}.jsonl", "w", encoding="utf-8") as f:
            for ex in rows:
                f.write(json.dumps(ex) + "\n")

    def stats(rows):
        return {"examples": len(rows), "tasks": len({e["task"] for e in rows}), "repos": len({repo_of(e) for e in rows}),
                "by_source": dict(collections.Counter(e["source"] for e in rows)),
                "by_engine": dict(collections.Counter(e.get("engine", "public") for e in rows)),
                "est_tokens": sum(e.get("est_tokens", 0) for e in rows)}
    manifest = {"inputs": a.clean, "judgments": a.judgments, "include_unjudged": a.include_unjudged,
                "public_unjudged_ok": a.public_unjudged_ok, "public_per_repo": a.public_per_repo, "public_max": a.public_max,
                "max_per_task": a.max_per_task, "train": stats(train), "val": stats(val), "excluded": dict(excluded),
                "val_tasks_own": sorted(val_tasks & {e["task"] for e in val}), "val_repos_public": sorted(val_repos),
                "unjudged_kept": unjudged}
    Path(f"{out}_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("train", "val", "excluded")}, indent=1))


if __name__ == "__main__":
    main()
