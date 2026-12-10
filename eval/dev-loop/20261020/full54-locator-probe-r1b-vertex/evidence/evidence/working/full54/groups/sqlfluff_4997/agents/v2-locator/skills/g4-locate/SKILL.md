---
name: g4-locate
description: Installs /tmp/locate.py, a one-call locator that ranks source files and enclosing functions/classes (with line ranges) for the identifiers and messages in an issue. Used through run_command.
---

Install once per task, as your first call: call run_skill_script with skill_name = g4-locate
and file_path = scripts/install.py (plain values, no other arguments). It prints INSTALLED,
and /tmp/locate.py then stays available for the whole task. Never install it again.

Then locate with one run_command call whose command is a single string, for example:

python3 /tmp/locate.py "parse_header HTTPConnection 'invalid header value'"

- Put every exact identifier, dotted name and error/message text from the issue inside the one
  double-quoted string, separated by spaces. Wrap a multi-word message in single quotes.
- It prints, for the top files: the file, the enclosing def/class with its start-end lines,
  and the matching lines, plus related test files and a suggested next read.
- Read only the top symbol's line range (one call), then edit.
