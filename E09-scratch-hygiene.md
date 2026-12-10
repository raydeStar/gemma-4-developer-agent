# E09 preflight: outside-worktree scratch hygiene

Status: frozen before probe. This is a CPU/filesystem preflight only, not an
agent candidate and not part of E08.

## Question

Is `/tmp` writable in the exact compatibility sandbox image, and does a
diagnostic file created there remain outside the repository status and binary
patch while a genuine source edit is still captured?

## Frozen method

- Image: `swebench-sandbox:compat-v1` at
  `sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d`.
- Start one uniquely named, owned, automatically removed container.
- Create a fresh synthetic Git worktree under `/workspace/e09-scratch-probe`.
- Commit one baseline source file.
- Write one diagnostic file to `/tmp/e09-diagnostic.py`.
- Prove status and diff remain empty.
- Modify the tracked source, prove the patch captures it, and prove neither
  status nor patch mentions the `/tmp` diagnostic.
- Record hashes and exact outputs; do not run an LLM, repository task, verifier,
  network request, or unrelated container operation.

Passing this probe establishes only the filesystem primitive. Any future E09
instruction/cleanup candidate still requires its own frozen task gate and must
not be bundled into E08.
