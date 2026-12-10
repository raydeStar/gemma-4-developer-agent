"""Filename-only fixtures for Kaggle's expansion of the held-out dataset."""
import csv
import importlib.util
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT/"eval/handoff-20261012/heldout-published-layout-20261013"
sys.path.insert(0, str(ROOT/"dev/kaggle-bench/dataset"))
import bench_heldout


class PublishedLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.config = {"task_source": "heldout", "heldout_dir": str(self.root)}

    def marker(self, relative):
        path = self.root/relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return path.parent

    def archive(self, member):
        with tarfile.open(self.root/"heldout.tar", "w") as output:
            entry = tarfile.TarInfo(member)
            entry.size = 0
            output.addfile(entry, io.BytesIO())

    def test_observed_remote_layout_fails_old_loader_and_passes_new_without_extracting(self):
        rows = list(csv.DictReader((AUDIT/"remote-file-list.csv").read_text(encoding="utf-8-sig").splitlines()))
        self.assertEqual(len(rows), 74)
        paths = [row["name"] for row in rows]
        self.assertNotIn("heldout.tar", paths)
        task_paths = [name for name in paths if name.endswith("/tasks.jsonl") or name == "tasks.jsonl"]
        self.assertEqual(task_paths, ["heldout/heldout/tasks.jsonl"])
        expected = self.marker(task_paths[0])
        spec = importlib.util.spec_from_file_location("old_heldout_layout", AUDIT/"bench_heldout.before.py")
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        with self.assertRaises(FileNotFoundError):
            old.data_directory(self.config, self.root)
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(bench_heldout.data_directory(self.config, self.root), expected)
        self.assertEqual(sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*")), before)

    def test_direct_and_single_nested_layouts_remain_supported(self):
        for relative in ("tasks.jsonl", "heldout/tasks.jsonl"):
            with self.subTest(relative=relative):
                expected = self.marker(relative)
                self.assertEqual(bench_heldout.data_directory(self.config, self.root), expected)
                (expected/"tasks.jsonl").unlink()

    def test_original_tar_layout_remains_supported(self):
        self.archive("heldout/tasks.jsonl")
        self.assertEqual(bench_heldout.data_directory(self.config, self.root), self.root/"heldout")

    def test_default_dataset_root_finds_kaggle_expansion(self):
        expected = self.marker("datasets/raydestar/gemma-heldout/heldout/heldout/tasks.jsonl")
        self.assertEqual(bench_heldout.data_directory({"task_source": "heldout"}, self.root), expected)

    def test_competition_default_ignores_heldout_markers(self):
        self.marker("heldout/heldout/tasks.jsonl")
        self.assertEqual(bench_heldout.data_directory({}, self.root),
                         self.root/"competitions/gemma-4-developer-agent")

    def test_ambiguous_roots_require_an_explicit_choice(self):
        self.marker("heldout/tasks.jsonl")
        self.marker("heldout/heldout/tasks.jsonl")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            bench_heldout.data_directory(self.config, self.root)
        selected = self.root/"heldout/heldout"
        self.assertEqual(bench_heldout.data_directory({**self.config, "heldout_dir": str(selected)}, self.root), selected)

    def test_missing_data_has_a_clear_error(self):
        with self.assertRaisesRegex(FileNotFoundError, "No held-out tasks"):
            bench_heldout.data_directory(self.config, self.root)

    def test_archive_without_supported_task_manifest_is_rejected(self):
        self.archive("unrelated/empty")
        with self.assertRaisesRegex(ValueError, "no supported"):
            bench_heldout.data_directory(self.config, self.root)


if __name__ == "__main__":
    unittest.main()
