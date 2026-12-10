---
name: verify-fix
description: Atomic AST-checked source editor (scripts/g4edit.py) and one-call differential verifier + dynamic call tracer (scripts/diffcheck.py).
---

# verify-fix (`g4edit.py` + `diffcheck.py`)

Provides two scripts under `skill_name: verify-fix`:

1. **`scripts/g4edit.py`** — Atomic AST-validated editor + one-call differential check:
   - Edit a source file and verify in one call:
     `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=["--replace", "path/to/file.py", "old_code", "new_code", "--check-code", "import ...; assert ..."])`
   - Edit only (rolls back automatically if `ast.parse` fails, refuses test files):
     `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=["--replace", "path/to/file.py", "old_code", "new_code"])`
   - Run differential check with inline check script:
     `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=["--check-code", "import ...; assert ..."])`
   - View numbered lines of a file:
     `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=["--view", "path/to/file.py", "1", "120"])`
   - Dynamic repository trace:
     `run_skill_script(skill_name="verify-fix", file_path="scripts/g4edit.py", args=["--trace", "--check-code", "import ..."])`

2. **`scripts/diffcheck.py`** — Differential verifier (if `check_issue.py` was written at the repository root or previously saved).
