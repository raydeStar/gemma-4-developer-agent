# E09 scratch-hygiene preflight

## Verdict

**QUALIFIED filesystem primitive only. No agent candidate has been admitted.**

Inside the exact `swebench-sandbox:compat-v1` image at
`sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d`,
`/tmp/e09-diagnostic.py` was writable. Creating it left a fresh repository's
`git status --porcelain` and `git diff --binary HEAD` exactly empty. A subsequent
tracked source edit appeared normally in both status and patch, while the
`/tmp` path and filename remained absent.

The uniquely named container was automatically removed. No real task, model,
GPU, network, verifier, reference patch, or unrelated container was touched.

Evidence:

- plan: `E09-scratch-hygiene.md`;
- probe: `official/probes/e09_tmp_scratch_probe.py`;
- receipt: `runs/e09-tmp-scratch-probe-20260926.json`.

This proves that `/tmp` can host diagnostic scratch without polluting the Git
patch. It does not prove that the model will reliably choose `/tmp`, clean old
workspace scratch, or preserve task quality. A future E09 instruction candidate
would still need its own frozen disjoint behavioral gate.
