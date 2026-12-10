import csv, sys, random, statistics, json
rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig', errors='replace')))
def tasks(s): return round(float(s or 0) * 58 + 0.49)   # truncated 2-dp score -> solved count
teams = [(tasks(r['Score']), int(r['SubmissionCount'] or 1)) for r in rows]
serious = [(t, n) for t, n in teams if t >= 7]            # 0.12 and up
print('teams', len(teams), 'serious(>=7)', len(serious), 'median subs', statistics.median(n for _, n in serious),
      'mean subs', round(statistics.mean(n for _, n in serious), 1), 'total subs', sum(n for _, n in serious))
actual = {k: sum(t >= k for t, _ in teams) for k in (11, 12, 13, 14, 15)}
print('actual teams at or above', actual)
rng = random.Random(20261123)
out = {}
for mean, sd in ((9.0, 0.9), (9.4, 1.1), (9.4, 1.3), (10.0, 1.2)):
    sims = []
    for _ in range(40):
        best = [max(round(rng.gauss(mean, sd)) for _ in range(min(n, 200))) for _, n in serious]
        sims.append({k: sum(b >= k for b in best) for k in (11, 12, 13, 14, 15)})
    avg = {k: round(statistics.mean(s[k] for s in sims), 1) for k in (11, 12, 13, 14, 15)}
    out[f'mean{mean}_sd{sd}'] = avg
    print(mean, sd, avg)
# submission counts of the top teams
top = sorted(teams, reverse=True)[:16]
print('top-16 (solved, subs):', top)
t20 = [n for t, n in teams if t == 12]; t18 = [n for t, n in teams if t in (10, 11)]
print('median subs at 12:', statistics.median(t20), ' at 10-11:', statistics.median(t18), ' at 13:', statistics.median([n for t, n in teams if t == 13]))
json.dump({'actual': actual, 'sim': out}, open('lb_noise.json', 'w'), indent=1)
