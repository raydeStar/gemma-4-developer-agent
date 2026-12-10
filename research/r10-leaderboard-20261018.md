# R10 (owner research, 2026-10-18): leaderboard and what beats 0.22 (digest)

- Public LB is 58 tasks. The top is 0.24 (Yurnero, Yike Xu), which is 14/58. Ranks 3-29 all sit at 0.22 = 13/58, so first place is one task above a crowded plateau. Identical resubmissions move about ±2 tasks. The private split (~62 tasks) decides the competition.
- "Gemma 4 Baseline | LB 0.24" (honghanhhh): the 0.24 is in the title only. Our pull (research/external-bundles-20261017.md) found a best visible score of 0.18 (V3) and no score on V5. Not trusted.
- Claims that LoRAs dominate the top: forum claim only, no visible adapter-to-score evidence. Public local LoRA studies found loss going down with no repair gain. Our own v5l+adapter test is the real check.
- 12B: same limits as 31B, about 1.9x decode (67 vs 35 tok/s), loader fixed in the latest wheelhouse. Idea: spend the speed on more calls or a revise cycle, not just swap the model.
- Wheelhouse v31 (2026-10-12) separates scoring pytest `verification_timeout_seconds` (default 300) from agent `timeout_seconds`. Our bench already downloads v31. Possible lever: a shorter agent command timeout.
- Skills risk: on 10-18 a forum post reports a skill-using submission scoring 0.00 with no error. Unresolved, so avoid skills in upload candidates for now. v2 has none.
- search_similar_code can return 136k-259k characters, which overflows context. v2 already bans the graph tools.
- Negatives: "Caveman Thinking" prompt scored 0.20; removing graph tools in the analyzer/editor lineage dropped it 0.13 -> 0.08.
