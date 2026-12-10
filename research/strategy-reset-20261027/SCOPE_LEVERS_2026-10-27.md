# Scope: the levers outside the weekly test slot, 27 Oct 2026 (Claude)

Owner asks: "scope a paper-track entry (outline, claims, evidence for each, what's left to measure, writing time) without starting the write-up yet" and "scope out these solutions, and give me prompts if needing to speak with other ai". The four levers come from [`PLAN_TO_FINAL_2026-10-27.md`](PLAN_TO_FINAL_2026-10-27.md). This document is scope only: nothing here is run, downloaded or written up yet.

**Bottom line:**
- **Paper track:** worth entering. It suits Overall Best Paper. It takes about 4–5 working days of mine and 2–3 h of yours, with no GPU, and it fits before 12 Nov with buffer.
- **Extra compute:** it removes compute as the bottleneck. Colab plus Vertex can add 1–3 full-power candidates a week, at about $30 or about 75 Colab units each.
- **Candidates are now the real bottleneck.** The best use of the other AIs is to *propose* candidates, not review ours (prompt A below).
- **Teaming:** possible until 25 Nov. Check the rules first; only you can do the outreach.

---

## 1. Paper track

**Facts** (Kaggle CLI 27 Oct, `COMPETITION_RECON.md`):

| | |
|---|---|
| Competition | `gemma-4-developer-agent-paper` |
| Prize pool | $35,000: Overall Best Paper $15k, Best New Resource $10k, Best New Application $10k |
| Field | 394 teams |
| Deadline | **12 Nov 2026, 23:59 UTC** |
| Our status | **not entered** (you need to join and accept its rules) |
| Format | Kaggle Writeup, ≤ 3,000 words; supporting artifacts allowed; original unpublished work |
| Judging | equal weight on novelty, quality/generalization, relevance, verifiability, clarity |

**Which award:** Overall Best Paper. We have no new application, and a "new resource" would need public, re-runnable data and tooling. Our task data is gated, so that is a stretch.

**Working title:** *Small effects under a hard wall: what controlled ablations of a Gemma 4 coding agent can and cannot detect.*

### Outline (≈ 3,000 words, 4–5 figures)

| § | Section | Words |
|---|---|---|
| 1 | Setting and question: a config-only agent, a 12 h wall, public vs private draws. Which levers move solves, and can a contestant even measure them? | 300 |
| 2 | Method: paired arms run concurrently on the scorer's hardware (Kaggle 4×L4, calibrated time scale); rules fixed before results; metadata-only readouts; three-model review with locked forecasts | 450 |
| 3 | **Measurement:** noise floor and minimum detectable effect | 400 |
| 4 | **The leaderboard is max-of-N** | 400 |
| 5 | **Accepted vs effective controls:** instructions get ignored, enforced limits work, and every prompt/skill/sub-agent variant is flat | 500 |
| 6 | **The budget is the lever, and the wall prices it:** calls, the time cap, thinking compensation | 550 |
| 7 | Short note: edit failures are common but not predictive | 150 |
| 8 | Limitations and transfer (4 dev repos vs hidden repos; bench easier by ≈ 0.06) | 250 |

### Claims, evidence, what's left

| # | Claim | Evidence we have | Strength now | Left to measure (CPU unless noted) |
|---|---|---|---|---|
| C1 | Identical runs of one bundle differ by up to ±3 tasks on 20; a +2/54 effect needs about two full54 pairs to show | v2 vs byte-identical v2 ×3 (−3, −1, −2 on 20 tasks); ten v2 full54 runs: 11, 14, 14, 12, 8, 12, 10, 13, 10, 10 (`research/r21-reset-20261026/ASSESSMENT_AND_PLAN_2026-10-26.md` §2.5; repeats in `research/candidate-grades-20261017.md` and `research/r21-reset-20261026/runs_extract.json`) | moderate | Per-task success rates from the repeated v2 runs, then a simulated detection-power curve by panel size and pair count. ≈ 2 h |
| C2 | The public top (0.22–0.24) comes from max-of-N draws of v2-class bundles; the private score is a fresh draw | Single draws of exact v2: 0.15, ≤ 0.13, ≤ 0.13; the 0.22 is a best-of-23; 0.24 teams have 7–19 entries; v24's own v17 drew 0.17 then 0.13; leaderboard tallies (`research/r21-reset-20261026/EXTERNAL_2026-10-26.md` §1–2.3); our budget-fit 0.15 / 0.12 | moderate | A simulation that rebuilds the top of the board from a per-task model plus entry counts. ≈ 3 h. **Anchor 57671612's score** (pending) |
| C3 | Prompt-level instructions about budget and workflow are mostly not followed; harness-enforced limits are | Self-counting followed in 1 of 53 steps; the two-phase scout ignored "≤ 10 calls"; described graph tools got 0 calls; a mandatory first call was followed 4/8. By contrast, the harness-enforced call cap, time cap and turn limit cannot be ignored, and moving the enforced `budget_warning` did move edits earlier (bf-tools22) (`STATUS.md` ideas ledger, `research/candidate-grades-20261017.md`) | moderate–strong | One table of activation rates, each tied to its source run. Re-check each number. ≈ 3 h |
| C4 | On v2, ~15 prompt/skill/sub-agent/sampling/thinking/model/LoRA variants are all flat or negative; only extra tool calls show a paired gain | `research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md` §1 (computed from `runs_extract.json` plus the 26/27 Oct screens) | strong for "no large effect"; weak for small ones (see C1) | None beyond C1's power framing |
| C5 | More calls help (+11 over 4 paired runs) but the hosted wall turns them into timeouts. A cap-for-calls trade keeps solves at ≈ 0.915 of v2's time | c32 runs; hosted 57605562 / 57639992 timed out; cliff bracket (0.954, 0.996] (`research/r21-reset-20261026/FRONTIER_2026-10-26.md`, Codex reconciliation); c32-7m screen | moderate | **Friday's two full54 confirmation runs** (results ≈ 1 Nov); anchor + c32-7m hosted outcomes |
| C6 | Under fixed call and time limits, a thinking cap does not shorten episodes: completion tokens stay the same and the agent takes more turns | option A: tokens 142.4k vs 142.6k, steps +7%, agent time −0.75%; think2048 −4%; budget-fit think2560 "took more steps" (`eval/dev-loop/20261030-friday/README.md`) | moderate (one clean run) | Per-episode tokens and steps across all thinking variants in our traces (think2048, fast6, k1024). ≈ 2 h |
| C7 | Edit-tool rejections are common (17% of episodes) but don't predict failure (36% vs 31% solved) | `research/strategy-reset-20261027/edit_failure_check.json` | moderate | Add the c32 arm. ≈ 0.5 h |
| (C8) | Optional sidebar: three LLM advisers' locked forecasts vs outcomes; all three missed option A's time effect | `research/strategy-reset-20261026/CONSENSUS.md` | weak (n = 2 forecasts) | Keep as a sidebar or drop |

**Artifacts for verifiability:** a public repo or Kaggle dataset holding the readout scripts, the rules and forecasts as fixed, and **metadata-only** extracts (task ids, timings, tool names, outcomes; no task code or patches).
- **Must check first:** whether the competition data rules allow sharing per-task metadata from the training tasks. If not, ship the scripts plus aggregate tables only.

**Risks:**
- Our findings go public. That mostly helps others stop wasting time on the levers we closed, and the c32 call lever becomes visible.
- Writing time competes with run babysitting, but not with GPU.
- "Original unpublished work": our notes are private, so fine.

**Timeline** (≈ 4–5 working days of my time; ≈ 2–3 h of yours):

| When | What |
|---|---|
| Wed 28 – Thu 29 Oct | C1, C2, C3, C6, C7 measurements; you join the paper competition and check its rules |
| Sat 31 Oct – Sun 1 Nov | Friday confirm results in (C5) |
| Mon 2 – Wed 4 Nov | Figures and full draft |
| Thu 5 – Fri 6 Nov | Adversarial review by Codex and Google (prompt B) |
| Sat 7 – Mon 9 Nov | Revise; package artifacts; your read-through |
| Tue 10 Nov | Submit (2 days of buffer) |

**Your actions:** join the paper competition (accepting its rules is yours to do); confirm the data-sharing reading; decide the title and author line; give the final OK to submit.

---

## 2. Extra compute (full-power tests beyond Kaggle's weekly slot)

One candidate = two full54 paired runs. Numbers come from memory notes and past receipts; **verify the balances before spending**.

| Source | What's left (last known) | Cost per candidate | Capacity | Caveats |
|---|---|---|---|---|
| Kaggle 4×L4 | 30 h/week, resets Sat 00:00 UTC | free (≈ 23–26 h) | 1/week | The scorer's hardware: keep time/wall checks here |
| Colab A100-80 | ≈ 187 units (22 Oct, not refreshed); 1,000 renew ≈ 10 Nov | ≈ 70–80 units (≈ $7–8 at ≈ $0.10/unit) | 1 now; then ≈ 1 per 2–3 days at your ≈ 33 units/day pace | Needs a busy cell; A100 timing is emulated, so it gives solve evidence only |
| Vertex spot A100-40 | $340 credit, $100/month spend cap (spend not refreshed) | ≈ $30 (two runs were $29–33 on 21 Oct) | ≈ 3/month at the cap | Runs from the PC via gcloud; spot preemption; emulated timing |

- **Net:** about 2–4 full-power candidates a week instead of 1. Compute stops being the constraint before 27 Nov; candidates become it.
- **Operational:** the Kaggle bench dataset only takes one new version at a time (a kernel mounts whatever is latest when it starts). Vertex uses its own dataset (`raydestar/gemma-vertex-submit`). Serialise the publishes.

---

## 3. Better candidates (the real bottleneck)

| Source | What it gives | Effort | Needs |
|---|---|---|---|
| Codex and Google **proposing** candidates (prompt A) | Up to 6 new ideas, each with a mechanism, failure class and CPU mechanism check | your 2 pastes; I grade the results Monday | — |
| 0.24 author's `runs.jsonl` (195 KB, Apache-2.0, `muhammedidris28/gemma4-agent-runs`; 18 practice runs) | Which tasks his versions solve. If they overlap our 54, we can compare v24 vs v2 per task | ≈ 1 h | **your OK to download** |
| v2 failure taxonomy refresh (`research/r11-v2-failure-taxonomy-20261018.md` exists; add the 415-episode extract) | Sizes each failure class (empty diff, wrong diff, time cap, call cap), so ideas aim at the big ones | ≈ 2 h | — |
| Weekly forum and leaderboard scan | New published bundles above 0.22; the other 0.24 teams | ≈ 1 h/week | — |

---

## 4. Teaming (merger deadline 25 Nov)

- **What it buys:** more ideas and compute, plus their completed runs as pick candidates.
- **What it costs:** prize split and coordination.
- **Check first** (rules page): Kaggle's merged-team submission-count limit; that final picks come from the merged pool; and the paper track's own team rules.
- **Who:** teams that publish openly and test carefully, for example the v24 author (0.24, public ledger and bundles) or cosmorin (gap-analysis notebooks).
- **Outreach is yours.** I shouldn't contact anyone. I can draft a message if you want.

---

## 5. Prompts for the other AIs

Paste each to Codex and to Google. Both prompts tell them to cite repo files and to write the files they claim. The last pasted "report" claimed files that did not exist.

### Prompt A: propose solve-side candidates (send to both)

```text
Gemma workspace, CPU-only research. Read AGENTS.md first. Then read, in this order:
- research/strategy-reset-20261027/CANDIDATE_GRADES_2026-10-27.md (every v2 variant tried and its paired result; the parked list)
- research/strategy-reset-20261027/PLAN_TO_FINAL_2026-10-27.md (policy: solve-side ideas get two full54 pairs or no test; one per week)
- research/r11-v2-failure-taxonomy-20261018.md
- research/r21-reset-20261026/FRONTIER_2026-10-26.md
- research/r21-reset-20261026/EXTERNAL_2026-10-26.md
- research/strategy-reset-20261027/edit_failure_check.json
- the option A result in eval/dev-loop/20261030-friday/README.md

Task: propose up to 3 NEW solve-side candidates on the v2 base. Rules:
- Nothing already on the parked list, unless you name new evidence that reopens it.
- Each must be implementable by editing only the bundle files: agent.yaml, configs/sampling.yaml, eval_config.yaml, prompts/system.md, or skills.

For each candidate give:
(1) the mechanism;
(2) the failure class it targets, sized from our traces with counts and file paths;
(3) why it survives the 12 h wall, with an estimated time cost;
(4) the exact bundle change;
(5) predicted net solves per 54 tasks vs v2, with a range;
(6) a CPU-only mechanism check we can run before spending GPU (how we would see in traces that the model actually changed behaviour).

Ground every number in a repo file and cite the path; write "unmeasured" where none exists. Grade your own candidates A–D against the existing grades.

No inference, GPU, Docker or uploads. Never open hidden tests, reference patches, fastapi_14482 or holdout content.

Deliverable: one dated file research/strategy-reset-20261027/<YOUR_NAME>_CANDIDATES_2026-10-28.md, and one dated section appended to research/strategy-reset-20261026/CONSENSUS.md. Preserve all prior text. The owner checks that the files you claim to have written exist.
```

### Prompt B: audit the paper claims (send to Codex now; Google optional)

```text
Gemma workspace, CPU-only. Read AGENTS.md, then research/strategy-reset-20261027/SCOPE_LEVERS_2026-10-27.md section 1 (a paper-track scope: claims C1 to C8 with evidence paths).

For each claim:
(a) recompute or verify every number from the cited files, and report any mismatch with both values;
(b) say whether the evidence supports the claim as worded, and give a corrected wording if not;
(c) name the strongest objection a reviewer would raise and what evidence would answer it;
(d) say whether a claim we are missing is better supported than one we have.

Also, if you can read the web: check the Kaggle rules for gemma-4-developer-agent and gemma-4-developer-agent-paper on (1) sharing per-task metadata derived from the training tasks, (2) paper team rules, (3) when writeups become public. Quote the rule text with URLs.

No inference, GPU, Docker or uploads. Never open hidden tests, reference patches, fastapi_14482 or holdout content.

Deliverable: research/strategy-reset-20261027/<YOUR_NAME>_PAPER_AUDIT_2026-10-28.md. Preserve all prior text. The owner checks that the file exists.
```
