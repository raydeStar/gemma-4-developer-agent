# Budget discovery results, October 3, 2026

**Both exact candidates are rejected under the frozen cheap gates. The hot
research stopped after one target pair: 9.00 agent minutes, 72 physical requests
and 41,615 completion tokens. B00 remains the retained control.**

| Rich 4006, first trial | B00, four minutes | TIME, six minutes |
|---|---:|---:|
| Qualified outcome | FAIL | FAIL |
| Agent seconds | 203.377 | 336.415 |
| Physical requests, including summaries | 31 | 41 |
| Completion tokens | 16,438 | 25,177 |
| Root / summary requests | 29 / 2 | 38 / 3 |
| Charged tool calls | 25 | 36 |
| Verifier exit | 124 | 1 |
| Termination | Completed | Completed |
| Submitted patch returned intact | Yes | Yes |

The first pair did not produce the required FAIL-to-PASS win. TIME is rejected
without launching FastAPI 14786 or the exact repeats. Those six TIME rows remain
UNRUN. TURNS retains its earlier CPU rejection: 80 turns exposed 20 additional
charged-tool request attempts after the 60-call budget was exhausted. Its eight
scheduled rows remain UNRUN. There were no retries or substitutions.

This is two real runs on one exposed task in one repository, one paired failure
tie, zero wins, zero losses and zero repeats. It is not cross-repository evidence.
No candidate improvement, leaderboard lift or general claim that larger budgets
never help is supported. The two exact budget ideas are closed for this block.

## What the extra time actually bought

The candidate ran 133.038 seconds longer, used ten more physical requests and
8,739 more completion tokens: 1.65x agent time, 1.32x requests and 1.53x tokens.
It performed further work rather than only extending reasoning. After 240 seconds
from the first physical request, capture shows three reads, two edits, four
commands and one submission across twelve physical requests. The four commands
returned exit 0; final verification still failed. Request-arrival timestamps do
not identify the exact session start, so this timing association has an unknown
offset and is not a causal counterfactual.

B00 had already submitted before its four-minute cap. The sampled trajectories
also differ before that boundary. TIME's verifier changed from a timeout to exit
1, but neither trajectory solved the task. This pair therefore supports the
predeclared rejection, not a claim that additional time caused or prevented a fix.

Both patches changed rich/cells.py. TIME also submitted five reproduction/test
scripts. Neither patch was scratch-only; neither was lost after submission.
There were no unknown tools or unknown completion-token requests. The event
audits link every physical request, declared tools, tool-call results, compaction
request, submitted/returned identity and verifier outcome. A diagnostic-like
command with an unknown exit code remains unknown. Truncation flags remain in
the event evidence; no successful command is treated as proof of task correctness.

## Infrastructure and bookkeeping

Docker was already healthy when work resumed. The WSL API and exact preserved
sandbox image matched, so no repair or shared-runtime restart was performed.
Both attempts used the same pinned v28 runtime, tools, model profile, sampling,
40-turn/60-tool limits, 60-second commands and original task worker. Only TIME's
agent time allowance differed. Owned model processes and sandbox aliases were
cleaned up; the original sandbox image remains intact.

B00's original receipt says UNVERIFIED because the first launcher omitted verifier
exit 124 from its failure classification. The pre-existing qualified Rich 4006
negative control explicitly identifies 124 as the known infinite-loop failure;
the unchanged schema-1 promotion gate also accepts 124 as a valid negative.
An append-only adjudication records FAIL. Its original receipt and patch remain
unchanged. No hidden assertions, verifier logs, test payload or reference patch
were inspected to make that decision.

The launcher also mistakenly treated the unrun suffix of a partial schedule as
a gap. CPU-checked r2 copies correct those two offline defects. The original
scripts, sealed package, plans, archives and thresholds remain unchanged. The
new continuation lock was sealed before TIME launched; model/tool/sandbox behavior
was unchanged. The r2 suite passed 35 tests, including six new test methods and
29 reused methods. The original 37-test receipt and 17 runtime CPU cases remain
preserved. CONTINUATION_R2.md and adjudication-r2.json explain the correction.

## Cost and decision quality

Total agent time was 539.793 seconds, below the target pair's ten-minute ceiling.
Across both owned attempts, separately measured startup was 13.746 seconds,
sandbox setup 7.725, verification 75.855 and cleanup 9.122. Other owner overhead
was 28.320 seconds. Total owned-attempt time was 674.559 seconds, or 11.24 minutes.
Every bounded phase remained within its declared allowance.

From the first attempt binding to the final candidate receipt, the elapsed decision
interval was 1,198.064 seconds, or 19.97 minutes. It includes about 8.73 minutes
outside the owned attempts, including bookkeeping diagnosis/correction and
preflight. Earlier preparation and full implementation wall time were not
separately instrumented and remain unknown. The bookkeeping test suite itself
took 0.766 seconds; that is not its entire repair cost.

The preserved fuller history contains twelve comparison runs on nine tasks,
seven passes and five failures; Rich 4006 previously failed twice. Three passing
runs on two tasks reached 40 root calls, so saturation alone is not a sound
rejection rule. There is no fuller outcome panel for these exact budget candidates
against which to estimate the cheap gate's false-rejection rate. That rate remains
unknown. The remaining scheduled runs were not spent; their avoided cost and
counterfactual outcomes were not measured. No process improvement is certified.

## Retained boundary and next research question

The final offline decision is BUDGET_HYPOTHESIS_CLOSED, with no next launch slot.
There is no survivor to validate, qualify or upload. The normal schema-1 gate and
uploader remain unchanged, and neither candidate is promotion-eligible. Local
Q4_0 GGUF/MTP performance is not hosted CT/vLLM or private-set fidelity. Six minutes
has not been proposed as a blanket hosted allocation.

The next research question is narrow: can issue-specific verification prevent
successful-looking diagnostics followed by a failing returned patch? These traces
provide examples worth auditing against passing counterexamples. A new mechanism
must still be specified and admitted before another run. Graph expansion,
delegation and training remain deferred. This closeout starts no further inference.

results-r1.json contains the measurements and denominators. The final schedule,
event audits, r2 CPU receipt and results manifest preserve the evidence. The
original preparation report remains historical; this document records the completed
development block. A small denominator still fits neatly on a silver tray.
