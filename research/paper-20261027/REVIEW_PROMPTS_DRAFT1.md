# Review prompts for paper draft 1, 31 Oct 2026 (Claude)

Open item 10 in [`PAPER_DRAFT.md`](PAPER_DRAFT.md): an adversarial review by Codex and Google before revision. This replaces scope prompt B in `research/strategy-reset-20261027/SCOPE_LEVERS_2026-10-27.md` §5, which was written before the draft existed.

The two prompts split the work rather than duplicating it:
- **Codex checks the numbers.** It recomputes every figure in the body from the cited files and scripts, and closes the open items the repo can answer.
- **Google checks the arguments and the outside world.** It referees each finding, verifies the rules and the two outside citations on the web, and scores the draft against the judging criteria.

Both review the draft as of commit `297e3242`, so the draft can stay put while they work. Neither is told where we think the weak spots are. Neither edits, commits or pushes; each writes one file under `research/paper-20261027/review/`, and the owner checks that the file exists. Neither uses GPU, Kaggle quota or paid compute.

Paste each prompt as it stands. They can run at the same time.

4 Nov: open items 4, 5, 6, 6a and 6b, and the §2 and §6-source markers, have since been closed in the working draft (each answer and its source is in the draft's open-items list). Codex still answers them from draft 1 at `297e3242`, so its answers check mine independently.

## Prompt for Codex: the numbers

```text
Gemma workspace, CPU-only review. Read AGENTS.md first.

You are auditing the numbers in a draft paper for the Kaggle Gemma 4 Developer Agent paper track: research/paper-20261027/PAPER_DRAFT.md as of commit 297e3242. If the file has changed since, read that version with `git show 297e3242:research/paper-20261027/PAPER_DRAFT.md`. The body runs from the title to the end of section 9. The "Sources for each section" table after it says where each section's numbers come from. A second reviewer is checking the arguments and the rules separately; do not coordinate with it.

1. Recompute every number in the body (Summary through section 9, including tables and figure captions) from its cited source. Where a script exists, re-run it: research/paper-20261027/c1_power.py, c2_maxofn.py, c3_activation.py, c6_thinking.py, c7_edit_failures.py, and eval/dev-loop/20261031-v2-shell/edit_shape.py (pass it eval/dev-loop/20261030-friday/info23-v2-shell-vs-v2/out-v1/kaggle-l4-ext-budgetaware-v2-vs-v2-shell/working/full54). Compare each output with the committed JSON and with the text. The c*.py scripts rewrite their own JSON in place. Afterwards, report `git status --short research/paper-20261027` (a changed JSON is itself a finding), then restore those files with `git checkout -- <path>`.
   For each number give: section; the draft's value; your value; the file and field or line it comes from; and one of MATCH / ROUNDING / MISMATCH / NO SOURCE.
2. Figures. Check research/paper-20261027/figures/figure-data.json against the draft's text and tables, and each figure's labels and annotations against that data. Figure 5's values are typed into figures.py by hand; trace each one to a primary source and report any that differ. Do not re-run figures.py (its PNGs depend on the matplotlib version).
3. Close what the repo can answer among the open items listed after the body: items 4, 5, 6, 6a and 6b, and the ⟦VERIFY⟧ in the §6 row of the sources table (point the RFT adapter results at run readouts, not STATUS.md). For each, give the answer and the file it comes from. Do not edit the draft.
4. Method claims in section 2 and 5, checked against the code:
   - readouts use only the metadata fields the draft lists;
   - the excluded task ids in experiments/process-v1/policy.json are dropped before any analysis;
   - the episode counts (1,732 in 18 runs; 1,246 with full traces);
   - "our call counter matches the harness's own (used/max) warnings in 8,498 of 8,498 cases".
5. Count the body's words two ways: prose only, and prose plus tables and figure captions. The limit is 3,000.
6. Finish with the three numbers you would least expect a careful reader to accept, and why.

Rules:
- No inference, GPU, model services, Docker, Kaggle kernel pushes, uploads or submissions. No paid compute.
- Never open hidden tests, reference or gold patches, fastapi_14482 material, or holdout content. Read run traces only through the functions in research/r21-reset-20261026/extract_runs.py or the committed JSON extracts. Never print patch text, model thoughts, tool output or test output.
- Do not edit any existing file, and do not commit or push. Write only your deliverable, plus any new helper script beside it.
- Cite a path (and field or line) for every number you state; write "unmeasured" where no source exists. Do not claim files you did not write.

Deliverable: research/paper-20261027/review/CODEX_REVIEW_DRAFT1.md, dated in its header.
- Start with a table of findings ranked MUST FIX (wrong or unsupported number), SHOULD FIX (rounding, ambiguity, a weak source), then COULD.
- Then the per-number table, then items 2 to 6.
The owner checks that the file exists.
```

## Prompt for Google: the arguments, the rules and the citations

```text
Gemma workspace, CPU-only review. Read AGENTS.md first.

You are refereeing a draft paper for the Kaggle Gemma 4 Developer Agent paper track: research/paper-20261027/PAPER_DRAFT.md as of commit 297e3242. If the file has changed since, read that version with `git show 297e3242:research/paper-20261027/PAPER_DRAFT.md`. The body runs from the title to the end of section 9; everything after it is working material. Our notes give the judging criteria as novelty, quality, relevance, verifiability and clarity; check that against the rules. A second reviewer is recomputing every number, so spot-check numbers only where an argument depends on one. Your job is the arguments, the rules and the outside citations. Do not coordinate with the other reviewer.

1. Arguments. Do this for each of the four findings in the Summary, and for each claim in sections 3 to 7 that a finding rests on.
   (a) Does the cited evidence support the claim as worded? If not, give wording that it does support.
   (b) What is the strongest objection a skeptical referee would raise? What evidence would answer it: something already in the repo (cite the path), or a CPU-only analysis we could run on existing data?
   (c) Is there an alternative explanation the draft does not rule out?
   Where the draft compares a model's prediction with an observation, say what that comparison does and does not show.
2. Coverage. Is there a better-supported finding in the repo that the draft leaves out? Cite the file. Is there a claim the draft should drop?
3. External facts. Use the web and quote the text with URLs.
   - The paper competition: its real Kaggle slug (our notes have both gemma-4-developer-agent-paper and google-the-gemma-4-developer-agent-paper-track). Its rules on:
     - the word limit, including whether tables and captions count;
     - required attachments;
     - team composition, and whether a paper entrant must also be in the main competition;
     - when writeups and attached resources become public.
   - The main competition (gemma-4-developer-agent): its rules on sharing information derived from the training tasks (task ids, per-task outcomes, timings, tool names), and on private sharing outside a team.
   - The two ⟦VERIFY⟧ citations:
     - the Ramp Labs report, "Coding agents ignore their own budgets", April 2026;
     - Kaggle discussion topic 746250, which compares thinking off and on (23 against 48 solves on 129 tasks).
     Say whether each exists and says what the draft says. If you cannot find one, say so; do not reconstruct it.
   - Prior work. Is there published work on agents ignoring in-prompt budgets or counting instructions, on max-of-N effects on public leaderboards, or on Kaggle public/private shake-up? If so, the novelty claims need a citation or softer wording; list the best two or three references.
   - The current public leaderboard top (score, team, entry count), and whether the team that posted 0.29 on 29 Oct has published its method.
4. Score the draft 1 to 5 on each judging criterion, with one sentence each. Then list the five changes that would raise the score most, in order. The body is near the 3,000-word limit, so each change must say what to cut to pay for it.
5. Disclosure (the owner decides; just list): which claims, published before the main competition's final deadline on 2 Dec, would most help a competitor?

Rules:
- No inference, GPU, model services, Docker, Kaggle kernel pushes, uploads or submissions. No paid compute.
- Do not sign in, join a competition, or accept rules on anyone's behalf. Read public pages only.
- Never open hidden tests, reference or gold patches, fastapi_14482 material, or holdout content. Read run traces only through the functions in research/r21-reset-20261026/extract_runs.py or the committed JSON extracts. Never print patch text, model thoughts, tool output or test output.
- Do not edit any existing file, and do not commit or push. Write only your deliverable, plus any new helper script beside it.
- Cite a repo path or a URL for every factual statement; write "not found" where you found nothing. Do not claim files you did not write.

Deliverable: research/paper-20261027/review/GOOGLE_REVIEW_DRAFT1.md, dated in its header.
- Start with a table of findings ranked MUST FIX (a claim the evidence does not support, or a rules problem), SHOULD FIX, then COULD.
- Then items 1 to 5 in order.
The owner checks that the file exists.
```

## After both come back

I read both files, check a sample of their claims against the repo myself, and write draft 2. Each change will name the review finding it answers. Findings I reject get one line each saying why. Draft 2 keeps the ⟦UPDATE⟧ items open until F2 run 2 and the shell-only pair 2 report after 7 Nov.
