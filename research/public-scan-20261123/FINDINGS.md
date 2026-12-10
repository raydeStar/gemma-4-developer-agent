# Public scan, 23 Nov 2026 (Claude Fable 5.2)

Owner, 23 Nov: "lets move forward today." Read-only work: Kaggle Code tab, four forum threads,
`official/competition/HARNESS_README.md`, and the public leaderboard file of 20 Nov. No inference,
no uploads, no reference or test patches opened.

## 1. The top of the board is what luck alone produces

`lb_noise.py` gives every team at 0.12 or better (4,765 teams, 50,296 submissions) its own
submission count and draws each submission from one shared setup (mean 9.4 of 58, sd 1.1: the
figures the env-fix author reports for the public budget-fit family over 13 runs).

| best score | teams, actual | teams, luck alone |
|---|---|---|
| 0.20 or better (12+) | 724 | 1,112 |
| 0.22 or better (13+) | 137 | 118 |
| 0.24 (14) | 16 | 5 |
| 0.25 or better (15+) | 0 | 0.1 |

Median submissions: 9 for teams at 0.17-0.18, 16 at 0.20, 21 at 0.22. Nobody has reached 15 in
50,000 submissions. Read: no visible team has a real edge; public rank is mostly submission count
and luck. Our v2-reads60 (six runs, mean 9.0, sd 0.9) sits in the same family.

## 2. Public notebooks posted since 14 Nov

| notebook | claim | read |
|---|---|---|
| jnliang/gemma4-envfix-020x3 | 0.20 three times running; family mean 9.41 over 13 | see section 3 |
| bliverrigpdoge/lb-0-22-3-tweaks-40-tool-calls-no-training | 0.22 | budget-fit + 40 calls + task text pinned in the system prompt; one best draw |
| ccuuuuy/lb-0-22-4-config-files-no-training | 0.22 | plain budget-fit, 28 calls, 8 min; one best draw |
| dennis6886/gemma-4-agent-0-18-exact-budget-aware-package | 0.18 | byte-identical copy of a bundle that scored 0.22 for its author |
| arsen123/gemma-4-reproducible-bundles-and-evidence-audit | 0.18 | the #2 team's published v31 agent, unchanged, one run; budget-fit baseline 0.12, one run |

## 3. The env-fix claim

Claim: the scoring image lacks `inline_snapshot` and `dirty_equals`; a one-call skill writes
stand-ins into site-packages; "un-winnable tasks become winnable"; 12, 12, 12 of 58.

Against the stated mechanism:
- Grading runs in a fresh Container B built from the base snapshot; only the patch crosses over
  (HARNESS_README section 4 and 8.2). Files the agent writes outside `/workspace` never reach it.
- Kaggle staff (forum 744259): the test set is filtered and a gold-patch submission "validates at
  100%". No hidden task is blocked by a missing library.

What could still be true: the agent's own sandbox gets the same cached test libraries, but other
test files in the repo may import the two missing ones, so the agent cannot run them. Stand-ins
would then let it check its work. That needs hidden repos that use these libraries: unknown.

Three runs at 12 from a mean-9.4 family is about 1 in 50,000 by chance for one team, but thousands
of teams try things and publish the ones that appear to work. My estimate that the effect is real
and worth +1.5 tasks or more: about one in ten.

Stand-ins: `test_deps_standins/dirty_equals.py` (4,973 bytes) and `inline_snapshot.py` (856 bytes)
in the Kaggle dataset `muhammedidris28/locbench-129` (Apache-2.0). The same dataset holds
gold-derived label files, which this workspace does not open.

## 4. Grades for the remaining upload slots (about six before 30 Nov)

| candidate | hosted evidence | grade |
|---|---|---|
| v2-reads60 + env-fix skill | 12, 12, 12 by one team on a sister setup; mechanism doubtful | C+ (best available, long shot) |
| #2 team's v31 bundle, unchanged | one run at 11 | C |
| public "0.22" four-file bundles | same family as ours, mean 9.4 | D |
| more v2-reads60 repeats | mean 9.0 over six | D (nothing left to learn) |

Proposed rule if the owner approves a trial: two hosted runs of the env-fix variant; both at 11 or
better (0.5% by chance at our level) and it takes the remaining slots and the final-pick shortlist;
otherwise back to v2-reads60.
