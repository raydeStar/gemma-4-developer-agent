"""Small-model prize odds, corrected 21 Nov 2026 (Claude Fable 5.2). CPU only. Supersedes the P(win) table of sizing.py.

What was wrong on 20 Nov: sizing.py gave our entry a run-to-run spread of 1.4 tasks (or binomial, about 1.9) while the
field was held to its public distribution. Hosted small-model runs are tighter than that:
  - a public write-up (dheerajpiduru, "Gemma 4 E4B: what moved the score and what didn't", 18 Nov) scored six E4B runs
    at 3, 3, 4, 5, 3, 4 of 58, and the same files twice at 5 and 4: sd about 0.8;
  - our 31B agent's five hosted runs: 10, 10, 8, 9, 9: sd 0.84;
  - the board itself: about 1,255 teams' bests top out at 7 with 30 at 6, which is what several thousand runs at
    about 3.7 +- 0.9 give.
Sanity check that sizing.py failed: an average entrant among N like entrants wins about 1 time in N.

Model: each field team's private score ~ round(normal(field_mean, sd)); ours ~ round(normal(mean, sd)); a tie loses
(we would be the latest entrant). Field size 1,255 or 600 (not every team will spend a final pick on its small entry).
  python research/small-model-20261120/sizing_v2.py -> sizing_v2.json
"""
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent


def field_max_samples(rng, teams, mean, sd, n=3000):
    return [max(round(rng.gauss(mean, sd)) for _ in range(teams)) for _ in range(n)]


def main(seed=20261121, n=300_000):
    rng = random.Random(seed)
    out = {'sd': 0.95, 'cases': {}}
    for teams in (1255, 600):
        for field_mean in (3.2, 3.7):
            fm = field_max_samples(rng, teams, field_mean, 0.95)
            row = {'field_best_private': {k: round(fm.count(k) / len(fm), 3) for k in sorted(set(fm))}, 'p_win': {}}
            for mean in (4, 5, 6, 7):
                wins = sum(round(rng.gauss(mean, 0.95)) > rng.choice(fm) for _ in range(n))
                row['p_win'][f'our_mean_{mean}'] = round(wins / n, 4)
            out['cases'][f'{teams}_teams_field_mean_{field_mean}'] = row
    (HERE / 'sizing_v2.json').write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
