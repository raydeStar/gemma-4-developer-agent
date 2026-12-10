"""Print the markdown tables used in FRONTIER_2026-10-26.md from analysis.json (no new computation)."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

A = json.loads((Path(__file__).resolve().parent / 'analysis.json').read_text(encoding='utf-8'))
B = A['B']
TPS = [6.5, 7.0, 7.25, 7.5, 7.75, 8.0]


def pct(x):
    return f'{100 * x:+.1f}%'


def grid(setname, rule, arms=(('c', [32, 31, 30, 29, 28]), ('v', [28]))):
    S = B[setname]
    print(f'\n{setname}, rule {rule}: cell = Δsolves vs v2(28,8) / summed-time change vs v2(28,8)\n')
    print('| config | ' + ' | '.join(f"T'={t}" for t in TPS) + ' |')
    print('|---|' + '---|' * len(TPS))
    for a, Ks in arms:
        for K in Ks:
            cells = []
            for t in TPS:
                v = S.get(f'{a}|K{K}|T{t}|{rule}')
                cells.append(f"{v['delta']:+d} / {pct(v['time_change'])}" if v else '')
            print(f"| {'c32' if a == 'c' else 'v2'} K={K} | " + ' | '.join(cells) + ' |')


def detail(setname, keys, rules):
    S = B[setname]
    print(f'\n{setname}\n')
    print('| config | time vs v2 [95% CI] | P(≤−3%) | P(≤−5%) | ' + ' | '.join(f'rule {r}: solves (v2) Δ [95% CI] P(Δ>0)' for r in rules) + ' |')
    print('|---|---|---|---|' + '---|' * len(rules))
    for a, K, t in keys:
        v = S[f'{a}|K{K}|T{t}|A']
        cells = []
        for r in rules:
            w = S.get(f'{a}|K{K}|T{t}|{r}')
            cells.append(f"{w['solves']} ({w['v2_solves']}) {w['delta']:+d} [{w['delta_ci'][0]:+.0f}, {w['delta_ci'][1]:+.0f}] {w['p_delta_pos']:.2f}" if w else '')
        print(f"| {'c32' if a == 'c' else 'v2'} K={K} T'={t} | {pct(v['time_change'])} [{pct(v['time_ci'][0])}, {pct(v['time_ci'][1])}] "
              f"| {v['p_time_le_-3']:.2f} | {v['p_time_le_-5']:.2f} | " + ' | '.join(cells) + ' |')


def mturns():
    S = A['B_maxturns']['pooled_traced']
    print('\nmax_turns (M), pooled r3+r4, c32 K=32 / v2 K=28; cell = rule B Δ, rule C Δ [CI], time [CI]\n')
    print("| config | T'=8 | T'=7.75 | T'=7.5 |")
    print('|---|---|---|---|')
    for a in 'cv':
        for M in (30, 32, 34, 36, 40, 80):
            cells = []
            for t in (8.0, 7.75, 7.5):
                b, c = S[f'{a}|M{M}|T{t}|B'], S[f'{a}|M{M}|T{t}|C']
                cells.append(f"{b['delta']:+d}, {c['delta']:+d} [{c['delta_ci'][0]:+.0f},{c['delta_ci'][1]:+.0f}], "
                             f"{pct(c['time_change'])} [{pct(c['time_ci'][0])},{pct(c['time_ci'][1])}]")
            print(f"| {'c32' if a == 'c' else 'v2'} M={M} | " + ' | '.join(cells) + ' |')
    v = A['B_maxturns']['v2_all_arms']
    print(f"\nv2 alone, all {v['episodes']} traced v2 episodes ({v['solved']} solved): LLM calls p50/p90/max "
          f"{v['llm_calls_p50_p90_max']}, solved {v['solved_llm_calls_p50_p90_max']}\n")
    print("| M | T'=8 B / C lost, time | T'=7.75 B / C lost, time | T'=7.5 B / C lost, time |")
    print('|---|---|---|---|')
    for M in (30, 32, 34, 36, 40, 48, 80):
        print(f'| {M} | ' + ' | '.join(
            f"−{v[f'M{M}|T{t}|B']['solves_lost']} / −{v[f'M{M}|T{t}|C']['solves_lost']}, {pct(v[f'M{M}|T{t}|C']['time_change'])}"
            for t in (8.0, 7.75, 7.5)) + ' |')


if __name__ == '__main__':
    for s in ('pooled_traced',):
        for r in 'ABC':
            grid(s, r)
    keys = [('c', 32, 8.0), ('c', 32, 7.75), ('c', 32, 7.5), ('c', 32, 7.0), ('c', 32, 6.5), ('c', 31, 7.75),
            ('c', 30, 8.0), ('c', 30, 7.75), ('c', 29, 7.75), ('c', 28, 8.0), ('c', 28, 7.75), ('c', 28, 7.5),
            ('v', 28, 7.75), ('v', 28, 7.5), ('v', 28, 7.0), ('v', 28, 6.5)]
    detail('pooled_traced', keys, 'ABC')
    for s in ('c32_r3', 'c32_r4', 'lean_r1'):
        detail(s, [k for k in keys if k in [('c', 32, 8.0), ('c', 32, 7.5), ('c', 31, 7.75), ('c', 28, 7.75), ('v', 28, 7.5), ('v', 28, 7.0)]], 'AC')
    for s in ('pooled_all4', 'c32_r1_approx', 'c32_r2_approx'):
        detail(s, [k for k in keys if k in [('c', 32, 8.0), ('c', 32, 7.75), ('c', 32, 7.5), ('c', 31, 7.75), ('c', 28, 7.75), ('v', 28, 7.5), ('v', 28, 7.0)]], 'A')
    mturns()
