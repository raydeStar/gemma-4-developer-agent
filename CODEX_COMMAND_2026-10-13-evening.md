# Codex command, 2026-10-13 evening (Claude's direction review; owner delegated push/pivot)

STATUS entries: one or two lines. Receipts go in files.

## Decisions

1. **12B: push.**
   - Finish the full 54-task held-out panel on the exact engine, with the same tasks as the 31B v4-editguard control
     (9/54, 13 timeouts).
   - If the run hits its cap with tasks missing, resume only the missing tasks in a fresh session. Up to **10 more
     units** are approved; report actuals.
   - **Readout:** paired resolved, timeouts, mean task minutes, schema-invalid calls and identical repeats, 12B vs 31B
     on identical tasks.
2. **Upload slot: hold until the 12B readout.**
   - **If 12B resolved ≥ 31B's on the paired tasks:** build `v12b-editguard`, which is `v4-editguard` plus the 12B
     model setting. Note that the declared model and the bundle's model field must both name the 12B variant (staff:
     all agents use one variant).
   - **Timing gate for that build:** 12B's mean task minutes on the exact engine ≤ 0.8 × 31B editguard's on the same
     engine. Since 31B editguard projects at about 1.10 × budget-fit locally, that puts 12B at about 0.88 × budget-fit,
     which passes the 0.9 relative gate.
   - **Otherwise** the fallback candidate is `v4-guard-fit5`. It passes the relative gate only marginally and solved
     11/54 locally vs budget-fit's 13, so recommend *not* uploading it, and say why.
   - Either way, ask the owner before any upload.
3. **New candidate: repeat guard.**
   - Make `v4-repeatguard` = `v4-editguard` plus one prompt rule: "Never send a tool call identical to an earlier one
     in this task; if a call gives the same result twice, change file, range or approach."
   - Motivation: the 31B exact-engine control has 216 identical repeats out of 1,567 calls.
   - Test it on the exact engine **in the same Colab session as the 12B completion if capacity allows**, otherwise next.
     Use whichever model wins step 1, paired against its editguard baseline.
4. **bf-locate: park.**
   - On the exact engine the model called it about 2.3 times per task (92 of 139 calls had a single term), with about
     6,700 characters of output each. Context bloat led to more timeouts (17 vs 13), and the solve result was 5 vs 9.
   - Revisit only as a one-call, at most ~1,500-character version.
5. **LoRA (on-policy rejection-sampling fine-tuning): push, re-sequenced.**
   - Re-point the generation bundle from `v4-locate-guard` to the deploy candidate decided in step 2.
   - **No paid generation before then.** If 12B wins, re-estimate the cost for 12B generation, expected about 2.5×
     cheaper than 72–141 units, and report it to the owner before launch.
6. **Evidence rule:** the local llama.cpp runs misled twice (locate +4 locally → −4 exact; editguard 13 → 9). From now on
   local runs are for timing projections and smoke tests only. Keep or drop decisions need exact-engine evidence.
7. **Docker: stays parked.** Report whether local FastAPI/Rich runs (Docker sandbox) still work. Do not fix it now.
