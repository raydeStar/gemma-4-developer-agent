---
name: skill-probe
description: Startup check. Prints SKILL_OK and the repository HEAD commit when skill scripts run in this sandbox.
---

Call run_skill_script with skill_name = skill-probe and file_path = scripts/probe.py
(plain values, no other arguments). It takes no input and changes nothing. A working
sandbox prints SKILL_OK on the first line and the HEAD commit of /workspace on the second.
