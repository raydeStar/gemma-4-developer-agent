"""Compare official wheel members and preserve public-source deltas only."""
import difflib
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    acquisition = json.loads((HERE / "acquisition.json").read_text(encoding="utf-8"))
    for row in acquisition["acquired"]:
        assert digest(HERE / row["path"]) == row["sha256"]
    pairs = [
        ("adk_submission", "adk_submission-0.2.11-py3-none-any.whl", "adk_submission-0.2.12-py3-none-any.whl"),
        ("swegemma", "swegemma-0.2.7-py3-none-any.whl", "swegemma-0.2.7-py3-none-any.whl"),
        ("google_adk", "google_adk-1.36.1-py3-none-any.whl", "google_adk-1.36.1-py3-none-any.whl"),
    ]
    result = []
    deltas = []
    for package, old_name, new_name in pairs:
        old = WORKSPACE / "official/wheelhouse" / old_name
        new = HERE / "wheels-v28" / new_name
        with zipfile.ZipFile(old) as a, zipfile.ZipFile(new) as b:
            old_members = {n: hashlib.sha256(a.read(n)).hexdigest() for n in a.namelist() if n.endswith(".py")}
            new_members = {n: hashlib.sha256(b.read(n)).hexdigest() for n in b.namelist() if n.endswith(".py")}
            changed = sorted(n for n in set(old_members) | set(new_members) if old_members.get(n) != new_members.get(n))
            for name in changed:
                before = a.read(name).decode("utf-8").splitlines(True) if name in old_members else []
                after = b.read(name).decode("utf-8").splitlines(True) if name in new_members else []
                deltas.extend(difflib.unified_diff(before, after, fromfile=f"archived/{name}", tofile=f"v28/{name}"))
            result.append({"package": package, "archived_path": old.relative_to(WORKSPACE).as_posix(),
                           "archived_sha256": digest(old), "v28_path": new.relative_to(WORKSPACE).as_posix(),
                           "v28_sha256": digest(new), "archive_identical": digest(old) == digest(new),
                           "python_members_changed": changed,
                           "archived_python_members": old_members, "v28_python_members": new_members})
    frozen = json.loads((WORKSPACE / "experiments/restart-2026-10-03/preservation.json").read_text(encoding="utf-8"))
    checks = [{"path": row["path"], "sha256": digest(WORKSPACE / row["path"]),
               "matches_restart_receipt": digest(WORKSPACE / row["path"]) == row["actual_sha256"]}
              for row in frozen["files"]]
    assert all(row["matches_restart_receipt"] for row in checks)
    receipt = {"compared_at_utc": datetime.now(timezone.utc).isoformat(), "plan_sha256": digest(HERE / "PLAN.md"),
               "packages": result, "protected_before": checks}
    with (HERE / "source-comparison.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    with (HERE / "public-source-diff.txt").open("x", encoding="utf-8") as stream:
        stream.writelines(deltas)
    print(json.dumps([{k: row[k] for k in ("package", "archive_identical", "python_members_changed")} for row in result], indent=2))


if __name__ == "__main__":
    main()
