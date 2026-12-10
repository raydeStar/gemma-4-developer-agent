---
name: lookup
description: One-call code lookup. Give it function, class, method or variable names (Name, Class.method, pkg.module.func), file paths, or error-message text; it prints each definition's full source with file and line range, where it is used, the tests that mention it, and outlines of the given files.
---

# lookup

Call `run_skill_script` with `skill_name: lookup`, `file_path: scripts/lookup.py` and `args` as a list of up to 6
strings, one name per list item (for example the three items Console.print, strip_control_codes and rich/markdown.py).

Each argument can be:
- `Name`: every function, class or module-level variable with that name, with full source (long ones shortened to
  an outline that gives the line range of each part).
- `Class.method` or `package.module.function`: that definition only.
- `path/to/file.py`: an outline of the file (imports, classes, methods and functions with line ranges).
- `path/to/file.py:Name`: `Name` inside that file only.
- Any other text (an error message, a string constant): the lines that contain it.

Under each definition it lists where the name is used (source first) and which test files mention it. The code is
printed exactly as in the file, so you can copy lines from it into `edit_file`. It never changes the repository.
