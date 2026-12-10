"""Project a bundle's hosted wall time against the 12-hour Notebook limit from a local run (CPU only).

    python dev/loop/project_hosted_time.py <run label or dir> [--cap MIN] [--tasks 120,129] [--overhead 1,2] [--scale 2.5]

v4 (57054295, 36 calls / 8 min) ended in Notebook Timeout on 2026-10-12. Our earlier projection used FastAPI/Rich runs,
where tasks finish fast; on unfamiliar repositories (the held-out set, the best stand-in for the hidden repos) tasks
run much longer. This takes a local run's per-task durations, converts them to hosted-equivalent minutes (local seconds
x the run's time scale, default 2.5), optionally re-caps them at --cap minutes, and prints the projected total for
the given hidden-task counts and per-task overheads (setup plus the scorer's verification, which uses a fixed
300-second pytest; ~1-2 min is a guess), plus ~8 min of vLLM start-up.

Known bias: there is no held-out run of budget-fit (which finished on the scorer at 28 calls / 8 min) to calibrate
against, so treat totals within ~1 h of 12 h as unsafe.
"""

import argparse
import glob
import json
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--cap", type=float, help="re-cap each task at this many hosted minutes")
    ap.add_argument("--tasks", default="120,129")
    ap.add_argument("--overhead", default="1,2", help="per-task setup + verification minutes")
    ap.add_argument("--scale", type=float, default=2.5, help="local-to-hosted time factor (run_local --time-scale)")
    a = ap.parse_args()
    d = a.run if os.path.isdir(a.run) else sorted(glob.glob(os.path.join(ROOT, "eval/dev-loop", f"*-{a.run}")))[-1]
    rows = [json.loads(line) for f in glob.glob(os.path.join(d, "**/task_results.jsonl"), recursive=True)
            for line in open(f, encoding="utf-8")]
    mins = [(r.get("duration_seconds") or 0) * a.scale / 60 for r in rows]
    if a.cap:
        mins = [min(m, a.cap) for m in mins]
    print(f"{d}\nn={len(mins)} hosted-equivalent min/task: mean {statistics.mean(mins):.2f}, median "
          f"{statistics.median(mins):.2f}, max {max(mins):.2f}; resolved {sum(bool(r.get('resolved')) for r in rows)}")
    for n in (int(x) for x in a.tasks.split(",")):
        for over in (float(x) for x in a.overhead.split(",")):
            total = (n * (statistics.mean(mins) + over) + 8) / 60
            flag = "TIMEOUT" if total >= 12 else ("unsafe" if total >= 11 else "ok")
            print(f"  tasks={n:3d} overhead={over:.0f} min -> {total:5.1f} h  {flag}")


if __name__ == "__main__":
    main()
