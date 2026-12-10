"""Summarize a Kaggle bench run: outcomes, timing and measured hosted vLLM speed.

Usage: python dev/kaggle-bench/analyze_bench.py <path to bench/summary.json>
"""

import json
import sys


def first(delta, *names):
    for name in names:
        if name in delta:
            return delta[name]
    return None


def main():
    summary = json.load(open(sys.argv[1], encoding="utf-8"))
    print("env:", json.dumps(summary.get("env"), indent=1))
    print("server:", summary.get("server"))
    totals = {"gen": 0.0, "prompt": 0.0, "decode_s": 0.0, "e2e_s": 0.0, "calls": 0, "wall": 0.0}
    keys = set()
    seen_shared = set()
    print("concurrency:", summary.get("concurrency", 1), "time_scale:", summary.get("time_scale", 1.0))
    for row in summary["runs"]:
        if "skipped" in row:
            print(f"  {row['task']:15} SKIPPED ({row['skipped']})")
            continue
        d = row.get("vllm_delta", {})
        keys |= set(d)
        gen = first(d, "vllm:generation_tokens_total") or 0
        prompt = first(d, "vllm:prompt_tokens_total") or 0
        decode_s = first(d, "vllm:request_decode_time_seconds_sum") or 0
        e2e_s = first(d, "vllm:e2e_request_latency_seconds_sum") or 0
        reqs = first(d, "vllm:e2e_request_latency_seconds_count", "vllm:request_success_total") or 0
        rate = gen / decode_s if decode_s else None
        print(f"  {row['task']:15} resolved={row.get('resolved')} wall={row.get('wall_seconds')}s "
              f"agent={row.get('duration_seconds')} calls={row.get('total_llm_calls')} reqs={reqs:.0f} "
              f"gen={gen:.0f} prompt={prompt:.0f} decode={decode_s:.0f}s "
              f"decode_tok/s={rate and round(rate, 1)} s/req={e2e_s / reqs if reqs else 0:.2f} "
              f"err={str(row.get('error_message') or row.get('exception') or '')[:70]}")
        if row.get("vllm_delta_shared"):
            # concurrent arms share one metrics window: count its tokens/time once
            key = json.dumps(d, sort_keys=True)
            if key in seen_shared:
                totals["wall"] += row.get("wall_seconds") or 0
                continue
            seen_shared.add(key)
        totals["gen"] += gen
        totals["prompt"] += prompt
        totals["decode_s"] += decode_s
        totals["e2e_s"] += e2e_s
        totals["calls"] += reqs
        totals["wall"] += row.get("wall_seconds") or 0
    if totals["decode_s"]:
        print(f"\nOVERALL decode {totals['gen'] / totals['decode_s']:.1f} tok/s; "
              f"{totals['e2e_s'] / max(totals['calls'], 1):.2f} s per request; "
              f"{totals['gen']:.0f} generated, {totals['prompt']:.0f} prompt tokens; task wall {totals['wall']:.0f}s")
    print("\nvLLM metrics seen:", sorted(keys))

    bundles = summary["config"]["bundles"]
    if len(bundles) > 1:
        cells = {}
        for row in summary["runs"]:
            if "skipped" not in row:
                cells[(row["task"], row["bundle"])] = row
        print("\nPAIRED (task: " + " | ".join(bundles) + ")")
        wins = losses = 0
        for task in summary["config"]["tasks"]:
            marks = []
            for b in bundles:
                r = cells.get((task, b))
                marks.append("—" if r is None else ("PASS" if r.get("resolved") else
                             "fail" + (" (crash)" if r.get("patch_chars") == 0 and r.get("error_message") else "")))
            print(f"  {task:15} " + " | ".join(f"{m:12}" for m in marks))
            a, b = cells.get((task, bundles[0])), cells.get((task, bundles[1]))
            if a and b:
                wins += bool(a.get("resolved")) and not b.get("resolved")
                losses += bool(b.get("resolved")) and not a.get("resolved")
        for b in bundles:
            done = [r for (t, bb), r in cells.items() if bb == b]
            print(f"  {b}: {sum(bool(r.get('resolved')) for r in done)}/{len(done)} resolved, "
                  f"mean wall {sum(r.get('wall_seconds') or 0 for r in done) / max(len(done), 1):.0f}s")
        print(f"  {bundles[0]} vs {bundles[1]}: {wins} wins, {losses} losses")


if __name__ == "__main__":
    main()
