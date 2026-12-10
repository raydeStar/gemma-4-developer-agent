"""Exercise the notebook downloader without credentials, tasks, or inference."""
import ast
import csv
import importlib.util
import io
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("notebook", HERE / "make_bench_notebook.py")
notebook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notebook)
download_source = next(source for kind, source in notebook.CELLS if "def kdl(" in source)
# Extract only the two pure downloader definitions, leaving notebook setup unexecuted.
definitions = ast.Module(body=[node for node in ast.parse("\n".join(
    "pass" if line.startswith("!") else line for line in download_source.splitlines())).body
    if isinstance(node, ast.FunctionDef)], type_ignores=[])
namespace = dict(csv=csv, io=io, Path=Path, PurePosixPath=PurePosixPath,
                 subprocess=subprocess, zipfile=zipfile)
exec(compile(definitions, "notebook-downloaders", "exec"), namespace)


class DownloadLayoutTests(unittest.TestCase):
    def exercise(self, files, listing_override=None, omit=False):
        listing = io.StringIO()
        writer = csv.writer(listing)
        writer.writerow(["name", "size", "creationDate"])
        writer.writerows((name, len(data), "2026-10-13") for name, data in files.items())
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            if command[1:3] == ["datasets", "files"]:
                return subprocess.CompletedProcess(command, 0, listing_override or listing.getvalue(), "")
            if "-f" not in command:
                return subprocess.CompletedProcess(command, 1, "", "404 Client Error")
            name = command[command.index("-f") + 1]
            directory = Path(command[command.index("-p") + 1])
            if not omit:
                (directory / PurePosixPath(name).name).write_bytes(files[name])
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch.object(subprocess, "run", fake_run):
            namespace["kdl"](["datasets", "download", "owner/test"], root)
        return root, calls

    def test_same_basename_locks_keep_distinct_directories_and_bytes(self):
        files = {"heldout/heldout/env/one/requirements.lock": b"one==1\n",
                 "heldout/heldout/env/two/requirements.lock": b"two==2\n",
                 "heldout/heldout/snapshots/toy_1.tgz": b"synthetic snapshot placeholder"}
        root, calls = self.exercise(files)
        self.assertEqual({p.relative_to(root).as_posix(): p.read_bytes()
                          for p in root.rglob("*") if p.is_file()}, files)
        self.assertEqual(len([c for c in calls if "-f" in c]), len(files))

    def test_observed_74_file_listing_preserves_entire_tree(self):
        audit = HERE.parents[1] / "eval/handoff-20261012/heldout-published-layout-20261013/remote-file-list.csv"
        names = [row["name"] for row in csv.DictReader(audit.read_text(encoding="utf-8-sig").splitlines())]
        self.assertEqual(len(names), 74)
        files = {name: str(index).encode() for index, name in enumerate(names)}
        root, _ = self.exercise(files)
        self.assertEqual({p.relative_to(root).as_posix(): p.read_bytes()
                          for p in root.rglob("*") if p.is_file()}, files)

    def test_csv_quoted_name_and_flat_files(self):
        root, _ = self.exercise({"folder/a,b.txt": b"comma", "flat.py": b"flat"})
        self.assertEqual((root / "folder/a,b.txt").read_bytes(), b"comma")
        self.assertEqual((root / "flat.py").read_bytes(), b"flat")

    def test_missing_file_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, "Missing or incomplete"):
            self.exercise({"folder/a": b"a"}, omit=True)

    def test_paginated_listing_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, "incomplete"):
            self.exercise({"a": b"a"}, listing_override="Next Page Token: more")

    def test_unsafe_paths_are_rejected(self):
        for name in ("../escape.txt", "/absolute.txt", "folder\\escape.txt"):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                self.exercise({name: b"a"})


if __name__ == "__main__":
    unittest.main()
