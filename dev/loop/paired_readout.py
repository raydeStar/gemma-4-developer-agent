"""Paired readout with an early-stopping call: wins/losses on the same tasks between two bundles.

    python dev/loop/paired_readout.py <bench summary.json | run dir> [--a bf-verifyskill4] [--b bf-lookup] [--total N]

Reads a (possibly still growing) Kaggle/Colab bench summary.json. Counts paired tasks where exactly one bundle passed
(discordant pairs: B wins / A wins) and reports a two-sided sign test on them, plus timeouts and errors per bundle.
Call rule (decided before looking at results): stop early with a winner when the sign test gives p < 0.05 with at
least 6 discordant pairs; call it a tie when even sweeping every remaining task could not reach p < 0.05; otherwise
keep running.
"""

import argparse
import json
import math
import os


def sign_p(wins, losses):
    """Two-sided exact sign test p-value for wins vs losses (ties excluded)."""
    n, k = wins + losses, min(wins, losses)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--a", default="bf-verifyskill4")
    ap.add_argument("--b", default="bf-lookup")
    ap.add_argument("--total", type=int, help="planned number of paired tasks (default: from the config)")
    x = ap.parse_args()
    f = x.path if x.path.endswith(".json") else os.path.join(x.path, "bench", "summary.json")
    s = json.load(open(f, encoding="utf-8"))
    total = x.total or len(s["config"].get("tasks", []))
    runs = {}
    for r in s["runs"]:
        if "skipped" not in r:
            runs.setdefault(r["task"], {})[r["bundle"]] = r
    pairs = {t: d for t, d in runs.items() if x.a in d and x.b in d}
    bw = sum(1 for d in pairs.values() if d[x.b].get("resolved") and not d[x.a].get("resolved"))
    aw = sum(1 for d in pairs.values() if d[x.a].get("resolved") and not d[x.b].get("resolved"))
    both = sum(1 for d in pairs.values() if d[x.a].get("resolved") and d[x.b].get("resolved"))
    neither = len(pairs) - bw - aw - both
    p = sign_p(bw, aw)
    left = max(0, total - len(pairs))
    best_case = min(sign_p(bw + left, aw), sign_p(bw, aw + left))
    if bw + aw >= 6 and p < 0.05:
        call = f"STOP: {x.b if bw > aw else x.a} wins"
    elif best_case >= 0.05:
        call = "STOP: tie (no remaining outcome can reach p < 0.05)"
    else:
        call = "CONTINUE"
    tmo = {b: sum(1 for d in pairs.values() if "timeout" in str(d[b].get("error_message") or "").lower()) for b in (x.a, x.b)}
    print(f"paired {len(pairs)}/{total}: {x.b} wins {bw}, {x.a} wins {aw}, both pass {both}, neither {neither}; "
          f"sign test p={p:.3f}; timeouts {tmo}")
    print(f"resolved: {x.a} {aw + both}, {x.b} {bw + both}  ->  {call}")


if __name__ == "__main__":
    main()
