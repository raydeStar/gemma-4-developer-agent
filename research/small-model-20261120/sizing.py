"""Sizing the $10,000 small-model prize (20 Nov 2026, Claude Fable 5.2). CPU only; no task content.

Board: the host's daily notebook (ryanholbrook/gemma-4-developer-agent-small-model-leaderboard, output leaderboard.csv,
read 20 Nov): 1,255 teams, each team's best public score, counts only kept here. Rules (forum 751104): best private
score with E2B or E4B, the entry must be one of the team's two final picks, same tie-break (earlier entry wins).

Rough model, stated so it can be argued with:
  field  each team's private score is one draw from the public distribution of team bests (optimistic for the field
         on luck, but it ignores that a few teams are really better than they look);
  us     private score ~ rounded normal(mean, sd), sd 1.4 (our 31B agent's hosted sd is 0.8 at mean 9.3), or
         binomial(58, mean/58) as the generous case;
  win    our score above the field's best; a tie loses, because we would be the latest entrant.
  python research/small-model-20261120/sizing.py -> sizing.json
"""
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
SOLVED_OF_58 = {7: 2, 6: 30, 5: 147, 4: 356, 3: 357, 2: 236, 1: 78, 0: 49}   # 0.12, 0.10, 0.08, 0.06, 0.05, 0.03, 0.01, 0
PANEL_TO_HOSTED = 9.2 / 13.0   # v2-reads60: hosted mean 9.2 of 58 (five runs) over panel mean 13.0 of 23 (four runs)
E4B_PANEL = {'e4b-v2r-c28': 7, 'e4b-v2r-c60': 4}   # one draw each, 11 Nov


def main(n=200_000, seed=20261120):
    rng = random.Random(seed)
    teams = sum(SOLVED_OF_58.values())
    scores = [k for k, c in SOLVED_OF_58.items() for _ in range(c)]
    field_max = []
    for _ in range(4000):
        field_max.append(max(rng.choice(scores) for _ in range(teams)))
    dist = {k: field_max.count(k) / len(field_max) for k in sorted(set(field_max))}
    out = {'teams': teams, 'field_mean_best_public': round(sum(k * c for k, c in SOLVED_OF_58.items()) / teams, 2),
           'field_best_private_distribution': dist,
           'our_e4b_hosted_estimate_of_58': {k: round(v * PANEL_TO_HOSTED, 1) for k, v in E4B_PANEL.items()}, 'p_win': {}}
    for mean in (3, 4, 5, 6, 7, 8):
        row = {}
        for name, draw in (('sd_1.4', lambda m: round(rng.gauss(m, 1.4))),
                           ('binomial', lambda m: sum(rng.random() < m / 58 for _ in range(58)))):
            wins = sum(draw(mean) > rng.choice(field_max) for _ in range(n))
            row[name] = round(wins / n, 4)
        out['p_win'][f'true_mean_{mean}_of_58'] = row
    (HERE / 'sizing.json').write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
