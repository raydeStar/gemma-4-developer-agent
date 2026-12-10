# What moved leaders from ~0.18 to 0.24: owner research (2026-10-10 ~16:40 MDT), checked against our evidence

Source: owner's research report (pasted). Leaderboard mirror 2026-10-10: Yurnero 0.24, Yike Xu 0.24, Francis Joseph 0.22,
several at 0.20. No leader has disclosed a recipe (LoRA, multi-agent or settings). Public LB = ~50% of the test set.

| Claim in the report | Our evidence | Effect on plans |
|---|---|---|
| LoRA may "load" without applying (forum report); prove it changes logits through the exact runtime first | Already proven on the Kaggle runtime (probe 2, 2026-10-10): zero-B adapter = base exactly (diff 0.0); small random rank-32/64 adapters shift logprobs (0.027 / 0.065) through `adk_submission.discover_adapters` + `VllmServer`, the scorer's own path. Our adapters target only decoder-layer linears (no tied `lm_head`), so the Gemma-4 lm_head/vocab patch issue does not apply | Gate already passed; tonight's held-out test (bf-tools36 vs +sft_v7 e1, 32 tasks) is the behavioral check. **Still open:** a scored submission with an adapter (one forum report of a system error) |
| Sampling: temp 0.0 47/129, 0.4 51, 1.0 51 | Our temp 0.4 (bf-temp04): Kaggle 4/8 = 4/8 and 2/8 vs 1/8, local 6/24 vs 7-8. Their 4-task spread is inside their own 50-vs-55 rerun spread | Stays C+; not worth exact-engine time ahead of lookup / LoRA |
| Thinking 2,048 no better | Our run 18: think2560 5/16 vs v4 6/16 | Agrees; thinking budget is not a lever |
| Graph semantic search returned empty 21/21 | Same finding (graph tools forbidden since bf-graph10; 0 useful calls) | Agrees; our useful-tool answer is the `lookup` skill (bf-lookup) |
| Lightweight verifier beats a multi-agent swarm | v4's verify-fix (execution-based differential check, nearby tests) is that design; v4 led its parent in 5/5 comparisons | Agrees with the current upload candidate |
| Budget progress, not calls; protected verification reserve | Prompt already has edit-by-12 / no exploration after 28 / verify-fix at most 3x | Nothing new to build |
| CV/LB mismatch (0.23 CV -> 0.12 LB, 0.24 -> 0.10) | Our byte-identical B00: 0.12 then 0.06; budget-fit 0.18 -> 0.15 for us | Judge by paired runs, not single LB scores |

Research worth requesting: has any team publicly confirmed a *scored* submission that used a LoRA adapter (and how it was packaged)?
