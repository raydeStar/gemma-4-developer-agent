# Live readiness: Docker startup blocks the first task

On 2026-10-03 the sealed discovery package passed its offline identity/eligibility
preflight again. The next slot remains time-1-1, B00 on Rich4006. No slot folder
was reserved and no model, task, verifier or upload ran.

The local GPU reported24,564MiB total and1,265MiB used, above the frozen21,500MiB
free-memory requirement. The installed WSL ADK1.36.1 matches585 package files in
the pinned wheel, with zero mismatches. Other observed dependency versions are
google-genai2.11.0, litellm1.102.1, pydantic2.13.5 and adk-eval-core0.1.0.

Docker Desktop was absent from the initial process inventory. Its installed
executable has a valid Docker Inc signature. A normal hidden startup was issued
at17:08:46 UTC with a predeclared120-second platform-startup allowance.
The backend failed at17:08:49 UTC before engine availability:

> initializing Ingest server; sailor-ingest.sock rename failed: The file cannot be accessed by the system.

SDK checks before and after startup found no /var/run/docker.sock and raised
DockerException. The Windows Desktop status CLI did not return; only that owned
read-only CLI invocation was cancelled. Failed Desktop/backend GUI processes
remain present. No engine/image availability is claimed. Qualified image ID
sha256:b0d4e08e372757ee1d90749392d5baceea373dcb1282a90c3da9d05451a3ed8d remains
the required binding, not a currently verified live image.

The source socket and its .stale counterpart are zero-byte reparse-point objects.
The two parent runtime directories are ordinary directories. The first contains
four other runtime endpoints; the second contains engine.sock and engine.sock.stale.
The inventory is preserved in readiness.json. No endpoint has been removed or
relocated, no Docker/WSL restart has been retried, and no persistent data or settings
have been modified as a repair.

This is an infrastructure blocker, not a TIME quality rejection. Both TIME and
all later real schedule rows remain UNRUN; the earlier TURNS CPU rejection stands.
The active goal is incomplete. The original no-retry rule prevents a speculative
campaign from being used to diagnose this environment.

## Concrete proposed recovery, pending permission

Allow one bounded recovery of the failed Desktop runtime: stop only the captured
failed Docker Desktop/backend processes after rechecking their PID/creation
identity; preserve the following two transient runtime directories by moving each
to a timestamped sibling backup; recreate empty directories; start the same signed
Docker executable once; then require the WSL socket/API and exact retained sandbox
image ID to verify. No WSL shutdown, dependency upgrade, image rebuild, factory
reset, data purge or persistent-volume operation is part of the proposal.

- C:\Users\Ayric\AppData\Local\Docker\run
- C:\Users\Ayric\AppData\Local\docker-secrets-engine

Before moving anything, verify both resolved paths and their timestamped backups
stay inside their explicitly named parent directories; confirm contents still
match the captured zero-byte endpoint inventory. Any changed process, unexpected
file or active engine blocks the move. Allow at most30 seconds to stop failed
processes,30 seconds for preservation/recreation and120 seconds for the single
startup; then30 seconds for read-only socket/image verification. No broad kill,
recursive deletion, prune or automatic follow-up repair.

This is a user-reported workaround, not a maintainer-certified or durable repair.
Reports describe a successful initial startup followed by recurrence on later
starts. The same installed4.90 startup symptom is independently reported in
[Docker issue675](https://github.com/docker/desktop-feedback/issues/675); runtime
directory preservation is discussed in
[Docker issue554](https://github.com/docker/desktop-feedback/issues/554).
Docker's [troubleshooting documentation](https://docs.docker.com/desktop/troubleshoot-and-support/troubleshoot/)
lists reset/data-cleanup options, which do not provide a narrow preservation proof.

Approval is required because this repairs shared Docker runtime directories and
stops Docker processes. The user's standing workstation preference, recorded in
MEMORY.md:810-811, requires explicit consent before disruptive Docker/WSL work.
The Kaggle experiment authorization has not been treated as blanket maintenance
permission. Once the platform is restored, continue the exact frozen TIME pair;
any task-attempt infrastructure failure still blocks continuation without retry.
