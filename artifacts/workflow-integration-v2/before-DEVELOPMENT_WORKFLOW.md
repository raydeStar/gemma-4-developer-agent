# Optional CPU development helpers

The separate MIT repository at
`C:\Users\Ayric\Source\Repos\agent-workflow-tools` supplies explicit handoff
snapshots and command receipts. `dev/workflow.ps1` uses this workspace's existing
Python environment and the two existing CPU checks in `dev/workflow.json`.
Set the process-local `AGENT_WORKFLOW_TOOLS` variable to a different checkout
location if needed; no global installation is required.

From this workspace, preview or run the existing checks:

```powershell
.\dev\workflow.ps1 verify --all
.\dev\workflow.ps1 verify --all --run --output artifacts/workflow-check-001.json
.\dev\workflow.ps1 verify --changed official/probes/promotion_gate.py
```

Preview is `PLANNED`, never PASS. Execution requires `--run` and a fresh receipt
name. The runner preserves a native failure code, records missing prerequisites
as `CANNOT_RUN`, stops on the first failure and retains remaining checks as
`NOT_RUN`. Logs accompany the receipt. These commands are the existing 45
synthetic promotion-contract tests and the frozen R2 launcher's default CPU
preflight. No execute/GPU flag is present. This does not qualify a candidate.

For continuity, copy the new repository's `examples/brief.json` to an explicit
local brief path and fill only permitted engineering summaries and references:

```powershell
.\dev\workflow.ps1 save --brief artifacts/engineering-brief.json --output artifacts/handoff-001.json
.\dev\workflow.ps1 resume --file artifacts/handoff-001.json
```

Resume checks the current root, revision (including an unborn checkout), branch,
configuration, and disk/index state of the explicitly listed handoff files.
`STALE` exits 3; `MATCH` exits 0 and still says saved claims are not fresh proof.
Changes outside that list are outside the content-hash scope. No raw diff,
transcript, task content, reference/test patch, hidden answer, quarantined or
holdout material belongs in a brief. This is operator context, never input to
an evaluated agent or a new consumption ledger.

`AGENTS.md`, `PROMOTION_POLICY.md`, the schema-1 promotion gate/uploader and all
frozen studies retain their existing authority. The protected AGENTS file was
not edited to add a route; this sidecar documents the optional launcher. Model
review uses the existing Codex review surface and the new repository's concise
`docs/REVIEW.md` guidance. A review does not score or promote an experiment.

Rollback: remove only this document and `dev/workflow.ps1`/`dev/workflow.json`.
Keep any generated evidence you need. Existing CPU commands still work directly;
there is no runtime dependency on this launcher in a candidate or uploader.
