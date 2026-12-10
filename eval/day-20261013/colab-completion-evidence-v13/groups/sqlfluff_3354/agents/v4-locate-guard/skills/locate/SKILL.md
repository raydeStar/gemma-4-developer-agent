---
name: locate
description: Rank Python source files from issue terms and show symbol outlines, exact source excerpts, and related test paths in one read-only call.
---

Call run_skill_script with skill_name="locate", file_path="scripts/locate.py", and args containing up to 12 terms from the issue, one per list item. Terms must be plain names or words only. Do not include brackets, quotes, parentheses, backticks, or code in any term. Use the identifier alone instead of a call expression. Useful items include Location.get_clearsky, ValueError, irradiance.py, CLI words, and an error-message fragment. No preliminary list_skills or load_skill call is needed.

The script searches Git-tracked Python files with deterministic BM25 ranking, separate test paths, and a strong exact-phrase bonus. It returns five source paths, outlines of the first three, and up to 150 exact source lines from the best matching definitions, within 10,000 characters. A number followed by a colon is the displayed line prefix; remove that prefix when copying file text into edit_file.

Use read_file only for the shown ranges or lookup for a specific follow-up symbol. Edit once the cause is located. This script does not run repository code, tests, or model calls and does not modify files.
