# E03j revision 1: repair local diagnostic fidelity and termination

Lane: harness capability. Preserve the completed E03i sources, run manifests,
raw captures and inconclusive verdict. The workspace has no initial Git commit;
use source SHA256 identities and new files instead of branches or worktrees.

Hypothesis: the actual pinned vocabulary decoder accepts every unchanged E03i
prefix while rejecting real prompt/count/grammar changes, and a contract failure
permits at most one upstream generation before the owning supervisor stops.

Implement this diagnostic correction in new E03j modules. Reuse the qualified
E03i runtime, model, schemas, sampling, public task identities and E03g grammar
mechanism. Use vocabulary-only C decoding; never normalize or reconstruct the
neural input from its displayed text. Serialize request admission and latch the
first fatal contract error. Write a sanitized stop signal in the owned run
directory; the WSL supervisor polls it and terminates its own child process group,
then executes the existing narrowly tagged sandbox cleanup.

Acceptance before live inference: actual C decoding plus byte-exact HTTP replay
of all 72 saved model responses (17 distinct prefixes), negative prefix/count/
grammar controls, concurrent and repeated failure requests cannot reach upstream
again, wrong authentication cannot trip the latch, and a real harmless WSL
process-group fixture proves fatal/watchdog termination and an unrelated child
survives. No generated commands or hidden tasks execute in these fixtures.
Run the relevant containing CPU suite once after focused checks pass.

This revision repairs instrumentation only. Today's hosted retry uses the
validated B00 neutral YAML package, after compilation/member/hash checks. There
is no evidence justifying a new agent prompt, reduced token cap, model swap or
LoRA configuration. Local server/proxy fixes cannot be included in the declarative
hosted package. Check fresh Kaggle allowance before any authorized upload; zero
remaining allowance blocks upload. Preserve exact hosted error and attempt state.

An optional future fresh live pair uses neutral then candidate, with an unchanged
candidate repeat only after strict/transport/argument/patch gates pass, following
the same E03i sentinel, 4-minute/60-call/40-turn caps and 12-minute admission bound.
Freeze new source hashes before that invocation. This repair qualification itself
uses no neural inference, full benchmark, holdout, upload or security workflow.
No hosted or task-quality gain follows from passing its diagnostic checks.
