# Plan to the final deadline, 27 Oct 2026 (Claude)

**Owner policy, 27 Oct:** "solve-side candidates get two full54 pairs or no test; 20-task screens only for time/wall checks. Plan the remaining weeks around one solve candidate per week." Saved to memory as the standing rule.

## Dates (corrected)

| Date | What | Source |
|---|---|---|
| 12 Nov, 23:59 UTC | **Paper track deadline** (separate prizes: $15k best paper, $10k best new resource, $10k best new application; judged on novelty, quality, relevance, verifiability, clarity, not on score) | `COMPETITION_RECON.md` |
| 25 Nov, 23:59 UTC | Entry and team-merger deadline | `COMPETITION_RECON.md`, `RESTART_HANDOFF_2026-10-03.md` |
| 2 Dec, 23:59 UTC | Final submission and selection | same |

The **"20 Nov idea freeze" and "30 Nov selection" were our own planning dates** (24 Oct plan), not Kaggle rules. The real limits are practical:
- a hosted run takes ≈ 24 h;
- only one upload can be pending at a time;
- both final picks must be completed runs by 2 Dec.

So the last new bundle should be uploaded by about 29 Nov, and the internal freeze can move to about **27 Nov**. That buys a fourth full-power week.

## Weeks (Kaggle quota resets Sat 00:00 UTC, which is Fri 17:00 MST from 6 Nov)

| Quota week | Solve slot: two full54 pairs (≈ 23 h expected, 26.5 h cap) | Leftover quota (≈ 3.5–7 h): time and wall checks only | Hosted (1 a day, 1 pending) |
|---|---|---|---|
| 31 Oct – 6 Nov | **c32-7m vs v2** (staged, rule fixed) | v24 screen, read as a time/wall check (below) | c32-7m if anchor 57671612 finished; otherwise per the results |
| 7 – 13 Nov | Top grade after week 1. Default: **v24 vs v2**, if its wall check passes | — | Bank completed runs of the current leader |
| 14 – 20 Nov | Next top grade, or a third pair for the leader if it is close | — | same |
| 21 – 27 Nov | Last solve slot (freeze ≈ 27 Nov), **or** the disjoint validation that `PROMOTION_POLICY.md` requires before a normal upload or promotion | — | Last new bundle by ≈ 29 Nov |
| 28 Nov – 2 Dec | — | — | Owner selects two completed runs |

Grade candidates each Monday ([`CANDIDATE_GRADES_2026-10-27.md`](CANDIDATE_GRADES_2026-10-27.md)). Build and CPU-check by Thursday, and fix the rule and predictions before Friday's reset.

## Effect on Friday's v24 screen

Under the policy, a 20-task screen may only answer a time or wall question. Friday's v24 screen stays staged, but its reading narrows:
- **The decision it informs:** whether v24 is eligible for week 2's full-power slot. That needs total duration ≤ v2 +5%, the duration part of the approved rule.
- **Its net solves are reported for information only.** They decide nothing.

## Levers outside the weekly slot

1. **Paper track.** Our evidence base fits its judging criteria (verifiability, generalization, clarity), and score does not count there:
   - pre-registered paired screens;
   - measured noise floors;
   - the hosted-wall calibration;
   - "thinking caps do not shorten episodes under fixed call and time limits";
   - "edit failures do not predict failure";
   - the max-of-N reading of the public board.

   It needs writing time, not GPU. Cost: our negative results become public before 2 Dec.
2. **More test throughput.** Colab and Vertex can each add full-power tests within the owner's budget. Rough estimates from past runs: one candidate (two full54 runs) ≈ $30 on Vertex, or ≈ 70–80 Colab units on A100-80. Each adds one more shot per week.
3. **Better candidates**, the real bottleneck:
   - ask the parallel reviewers to *propose* solve-side candidates from our failure taxonomy, not to review ours;
   - mine the 0.24 author's public per-task run data (`muhammedidris28/gemma4-agent-runs`, 18 practice runs) for which task types v24 solves;
   - watch for the other three 0.24 teams publishing.
4. **Teaming before 25 Nov.** It pools ideas, compute and completed runs. Merged teams share submission limits; check the rules before talking to anyone.
