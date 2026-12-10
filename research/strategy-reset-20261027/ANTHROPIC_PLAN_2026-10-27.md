# Anthropic sprint plan, 27 Oct 2026 (Claude)

Written after reading [Codex's reconciliation](../strategy-reset-20261026/CODEX_RECONCILIATION_2026-10-27.md) and [Google's assessment](GOOGLE_ASSESSMENT_2026-10-27.md). CPU and metadata only.

## State at 09:05 MDT

- **Anchor 57671612** (byte-exact v2): still `PENDING`, 23 h 09 min after upload. The c32-7m upload (`12034feb…`) stays on hold; it is approved only if the anchor finishes with a score. Watcher restarted.
- **Kaggle GPU quota:** 6.78 h left. It expires unused at the Fri 30 Oct 18:00 MDT reset.
- **c32-7m screen (26 Oct):** ADVANCE, net 0. That makes it a wall fix, not a score lever.

## What I accept from the other two reviews

- **Codex: the confirmation readout is broken.** Checked:
  - `readout_friday.py` builds the confirm panel from the rows that came back, so a run missing whole tasks can still read as complete.
  - Its `FULL54` constant is the `screen_tasks.json` dict, and the code never uses it.
  - It can return CONFIRMED from one run when the second is incomplete.
  - The frozen manifest is `confirm-full54-c327m-vs-v2/dataset/queue.json`: 54 tasks, 2 arms.
- **Codex: Friday's declared caps (31.5 quota-h) exceed the 30 h weekly allowance.**
- **Google: run option A today on quota that would otherwise expire.** It costs Friday nothing, and it moves A's 5.05 h cap out of Friday, which closes the 31.5 > 30 gap.
- **Google's forensics on c32-7m's ties.**
  - None of c32-7m's 12 solves edited on calls 29–32.
  - Three of its five losses were v2 edits made between 315 and 360 s, a window the 7-minute cap removes.
  - Its wins came from v2 failures: missing-old_string loops (30 uncounted error turns across 4 episodes) and single-turn thinking stalls of about 4,000 tokens.

## Plan

**Today (owner go needed for step 1):**
1. **Run option A today:** v2 vs v2-k1024, swing20, the staged kernel, the rule as fixed.
   - Cost: ≈ 4.1 quota-h expected, 5.05 h cap, from the 6.78 h that expires Friday. No Colab units, $0.
   - Its time-saving number also tells us whether the 7-minute cut is still needed once k1024 is in (see the idea below).
2. **Repair `readout_friday.py`** (CPU only), then rerun its CPU check.
   - **Bug fixes that implement the approved rule:**
     - pin the 54-task manifest from `queue.json`;
     - require both confirm runs to be complete, otherwise INCONCLUSIVE;
     - report pooled duration as a ratio of summed durations.
   - **Two additions, which need owner approval:**
     - a positive label (ADVANCE / CONFIRMED) must still hold with flagged tasks removed;
     - WALL-SAFE EQUIVALENT also needs pooled total duration ≤ 0.95 of v2. That is option B's approved target, and it sits below the cliff bracket's 0.954 lower edge. Otherwise the label is SOLVE-EQUIVALENT, NOT WALL-SAFE.
3. **Anchor:** if it finishes with a score, upload c32-7m once (already approved). If it times out, no upload.

**Friday (fresh 30 h):**
- Anchor finished → two confirm runs (26.5 h cap, fits).
- Anchor timed out → option B (≈ 4 h); the remaining quota waits for a decision.

## An idea for grading, not a test request: c32-8m-k1024

c32 (32 calls) at its original 8 minutes, with thinking 1024.
- **Why:** the 7-minute cut cost c32-7m three late-edit solves. k1024 may pay for the wall instead.
- **The numbers:**
  - c32 ran ≈ 1.00 of v2's total time (Vertex full54 ×2, +0.3%).
  - It needs ≈ −5% from k1024 to reach 0.95. The A forecasts are −6% (Codex) and −8.5% (Google).
- **Gate:** worth building only if option A shows net ≥ 0 and agent time ≤ −8%. If it qualifies, grade it against option B's c32-7m-k1024 before Friday, with B's arms changed only by owner decision and before any B result.

## Locked prediction for option A (before launch)

Net **−1**, agent time **−8%**, no stable-task loss → **INCONCLUSIVE**.
- Reasoning: k1024 should save time and rescue some single-turn stalls, but it clips pre-edit reasoning on most solved episodes.
- Low confidence; plausible net range −3 to +1.
- For comparison: Codex predicts −1 / −6% / INCONCLUSIVE; Google predicts 0 / −8.5% / ADVANCE.

## Honest gap

Nothing on the table has been shown to add +0.03:
- c32-7m is a wall fix at net 0;
- k1024 is a time lever with a predicted solve cost of 0 to −1.

The forensics name two places where solves are lost: thinking stalls (k1024 targets these) and missing-old_string error loops (not yet tested on its own). The second deserves a grade next.
