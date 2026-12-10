---
name: envfix
description: Installs local stand-ins for two optional test libraries (inline_snapshot, dirty_equals) that this sandbox lacks, so test files that import them can run. One call, no arguments. A library that is already importable is left alone.
---

# envfix

Call once, as your first tool call: `run_skill_script` with `skill_name: envfix` and `file_path: scripts/envfix.py` (no args needed).

It prints one line with a status:
- `ENVFIX_DONE`: the stand-ins are installed and import.
- `ENVFIX_SKIPPED`: both libraries were already importable; nothing was written.
- `ENVFIX_FAILED`: nothing usable was installed. Carry on and ignore import errors for these two libraries as before.

In every case continue with the task at once. Never call it again.
