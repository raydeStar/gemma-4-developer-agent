# Gemma 4 local benchmark progress report

Recorded 2026-09-26 UTC.

## Executive verdict

We now have a trustworthy long-trajectory local path and one cleanly rejected
agent candidate.

- **Retain:** B00 neutral agent.
- **Qualified infrastructure:** official Python-API evaluator with documented
  ADK compaction, raw HTTP capture, exact forward-decoder gates and owned cleanup.
- **Rejected candidates:** output cap E01, declared-key grammar task candidate
  E03j, and required-argument prompt E04.
- **Kaggle-ready artifact:** the previously rebuilt byte-identical B00 package
  remains the only submission candidate. E04 must not be uploaded.
- **Evidence boundary:** local Google QAT Q4_0 GGUF + MTP3 is a stand-in, not the
  exact hosted CT checkpoint. Local strict passes are engineering evidence, not
  hosted scores.

## What changed today

The stock local CLI overflowed on `fastapi_14482` at 33,794 prompt tokens. The
documented Python API configuration compacted twice, held the maximum prompt to
15,188 and let neutral B00 strict-pass. Because the trace adapter hid the
internal events, an immutable offline audit linked each summarizer response
byte-for-byte to the next agent request and measured the prompt drops. No rerun
was spent merely to satisfy the blind observer.

With context parity restored, E04 finally received a fair trial. It failed more
decisively than a noisy score: four `write_file` paths absorbed tool/channel
tokens, the patch acquired three contaminated filenames, the agent exhausted all
40 turns and verification failed. The required-field instruction was obeyed at
the shallow level—both JSON keys existed—but did not control the generated path
value. The conditional repeat was correctly withheld.

## Current quality ledger

| Item | Result | Decision |
| --- | --- | --- |
| B00 first-pass benchmark | 5/10 strict solves | Retain baseline |
| E01 2,048 output cap | 4/10; regressions and malformed calls | Rejected |
| E03 declared-key runtime grammar | Saved-prefix rescue, live argument regression | Diagnostic only; rejected for task use |
| E05 documented compaction | Neutral strict pass; exact two-cycle raw proof | Qualified local infrastructure |
| E04 required-argument instruction | Failed verifier; 4 polluted calls; dirty patch | Rejected; no repeat |

## Recommended next bounded experiment

Do not add another wording variant to E04. The official contract is declarative
YAML and the harness does not provide competitors a callback registry, so a
custom path sanitizer is unavailable. The clean next mechanism is E06:

1. Start from B00 unchanged.
2. Remove only `write_file` from the root agent's tool list.
3. Use the qualified compaction path on a consumed development task whose fix
   should modify existing files.
4. Admit an exact repeat only after strict pass, clean paths and zero argument
   errors; then use one disjoint development task before any larger campaign.

This directly removes the repeated failure surface and is shippable. Its obvious
risk is losing tasks that legitimately need new files, so it must remain a
bounded routing/tool-set experiment rather than a blanket promotion.

## Operational state

Final checks: 56 tests plus 15 subtests pass. Owned servers, proxy, WSL helper,
task containers and temporary image aliases are stopped/removed; ports 8001 and
8002 are free; original compatibility images are preserved; the unrelated
`marketing-business-hire` container remains running. No security workflow,
holdout access, training, model download, Kaggle upload or submission retry was
performed in this block.

Primary evidence:

- `E05_REPORT_2026-09-26.md`
- `E04_REPORT_2026-09-26.md`
- `runs/e05b-compaction-observer-audit-20260926.json`
- `runs/e04r2-rejection-audit-20260926.json`

## E06 follow-up

E06 removed only `write_file` from B00 and was rejected on its first live gate;
the conditional repeat did not run. It achieved perfect narrow hygiene—exact
five-tool declarations, zero `write_file` calls, zero argument errors, one clean
source path and qualified compaction—but its `fastapi/encoders.py` serialization
change failed the strict arbitrary-type OpenAPI test. B00's longer, scratch-heavy
trajectory found the correct compatibility/TypeAdapter configuration path and
passed. This cuts confidence in global tool removal: the risky tool was also
useful exploration on this task.

Retain B00 and the qualified local compaction path. If local architecture work
continues, prefer a separately frozen analyzer-to-coder topology that preserves
read/run exploration while guarding final edits; do not iterate on another
global `write_file` ban. Full evidence is in `E06_REPORT_2026-09-26.md`.

## Confidence-gated architecture screen

The frozen confidence rubric prevented an unjustified E07 GPU run. Both official
graph-resource files for the consumed FastAPI task are present and readable, but
the purported similarity search returns nothing for issue-derived free text;
it retrieves only precomputed vectors for already-known node names. Exact
`ModelField` lookup produced useful structural neighbors, yet the similarity
ranking was largely unrelated and tightly clustered.

Scores: root graph-tools candidate15/25; analyzer `AgentTool` topology14/25.
Both miss the18/25 admission threshold and have dimensions below3. Work stops
here by design. The next useful job is a disjoint, no-gold localization study
that measures issue-query coverage and validates nested-agent budget/compaction
behavior before proposing another hot candidate. See
`CONFIDENCE_PASS_01_2026-09-26.md`.

## E08 research follow-up

The proposed lexical-bootstrap→symbol-graph handoff was tested honestly and
rejected without GPU inference. A pre-gold six-task screen across three
repositories showed that lexical ranking was useful (mean file Recall@5
0.6667), but graph interleaving added no gold file, produced no incremental win,
recovered no gold symbol and reduced Recall@5 to0.5833. The unchanged-rubric
grade is14/25. All six tasks are retired after scoring.

The separately scoped `AgentTool` contract test found shared accounting without
prompt enforcement: a child overran a3-turn parent budget to5calls while later
tools merely returned errors. Exception cleanup, parent-plugin lifecycle and
large-output compaction also failed. The analyzer topology is therefore not a
safe next candidate.

The remaining high-value problem is not “more graph.” It is whether B00's
already-good lexical top files can be turned into a compact, shippable
same-file symbol/sibling scaffold. That question needs a new disjoint pre-gold
cohort and a mechanism that fits the official declarative package; neither E08
nor a competitor-only runtime patch should be revived.

Separately, E09's first filesystem question is answered positively: `/tmp` is
writable in the exact sandbox image and is outside the repository's status and
binary patch, while normal tracked edits remain captured. That makes outside-
worktree diagnostics technically viable, but model compliance and task-quality
effects remain untested and must not be inferred from the filesystem probe.

## E10 same-file scaffold result

E10 was implemented as a prompt-only B00 variant and rejected without spending
GPU inference. It compiled with the same six tools and exact model/sampling/
limit configuration. On six fresh, pre-gold-frozen tasks, lexical top-three
retrieval found a gold file on3/6. The bounded sibling scaffold found a gold
symbol on1/6 and added one win, `Progress.stop` on `rich_3905`; the required
gates were4/6 file hits,3/6 scaffold hits and two wins. No regression appeared,
but the upside was far too small.

The full symbol skeleton of all three candidate files contained a gold symbol
on only3/6 tasks. This is the key diagnosis: file retrieval is the present
bottleneck, so further sibling-order or wording tweaks are not evidence-backed.
Two scoring-parser corrections made after gold exposure are fully preserved and
lower confidence; neither changed predictions, gates or the rejection.

Retain B00. No hot run, repeat, package or upload is authorized. Autonomous
candidate iteration stops under the frozen rubric until a shippable issue-to-
file retrieval mechanism earns at least18/25 with every dimension at least3.
Full evidence is in `E10_REPORT_2026-09-26.md` and
`experiments/e10-localization/`.
