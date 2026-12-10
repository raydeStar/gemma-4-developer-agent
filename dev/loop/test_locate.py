"""Synthetic fixture checks; no benchmark tasks or answers are opened."""
import importlib.util
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("locate", ROOT / "submissions/bf-locate/skills/locate/scripts/locate.py")
locate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(locate)


class LocateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def tearDown(self):
        self.temp.cleanup()

    def add(self, path, source, tracked=True):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source, encoding="utf-8")
        if tracked:
            subprocess.run(["git", "-C", str(self.root), "add", "--", path], check=True,
                           capture_output=True)

    def test_clean_and_identifier_tokens(self):
        self.assertEqual(locate.clean(['`["Foo.bar", "bad input"]`', "'other'"]),
                         ["Foo.bar", "bad input", "other"])
        self.assertTrue({"get", "clear", "sky", "http", "response"} <=
                        set(locate.tokens("get_clear_sky HTTPResponse")))
        self.assertEqual(len(locate.clean([str(i) for i in range(20)])), 12)

    def test_phrase_boost_and_test_separation(self):
        self.add("src/decoder.py", 'def decode_payload():\n    raise ValueError("invalid sample payload")\n')
        self.add("src/other.py", 'def something():\n    invalid = sample = payload = 0\n')
        self.add("tests/test_decoder.py", "from src.decoder import decode_payload\n")
        repo = locate.Repo(self.root)
        ranked, _ = repo.rank(["invalid sample payload"])
        self.assertEqual(ranked[0]["path"], "src/decoder.py")
        self.assertFalse(any(r["path"].startswith("tests/") for r in ranked))
        result = locate.render(repo, ["invalid sample payload", "decode_payload"])
        self.assertIn("tests/test_decoder.py", result.split("TEST FILES")[1])

    def test_only_tracked_files_and_stable_ties(self):
        source = "def unique_widget():\n    return 1\n"
        for path in ["b.py", "a.py"]:
            self.add(path, source)
        self.add("untracked.py", source, tracked=False)
        repo = locate.Repo(self.root)
        ranked, _ = repo.rank(["unique_widget"])
        self.assertEqual([r["path"] for r in ranked], ["a.py", "b.py"])
        self.assertEqual(locate.render(repo, ["unique_widget"]), locate.render(repo, ["unique_widget"]))

    def test_exact_source_lines_and_bounded_output(self):
        source = "class Widget:\n" + "".join(
            f"    def unique_part_{n}(self):\n        return 'unique literal {n}'\n" for n in range(300))
        self.add("widget.py", source)
        output = locate.render(locate.Repo(self.root), ["unique", "Widget"])
        self.assertLessEqual(len(output), 10000)
        numbered = re.findall(r"^(\d+): (.*)$", output, re.M)
        self.assertTrue(numbered)
        self.assertLessEqual(len(numbered), 150)
        for number, line in numbered:
            self.assertEqual(line, source.splitlines()[int(number)-1])

    def test_broken_python_and_no_match(self):
        self.add("broken.py", "def unique broken\n  value = 1\n")
        repo = locate.Repo(self.root)
        self.assertIn("cannot parse", locate.render(repo, ["unique"]))
        self.assertIn("No matching", locate.render(repo, ["missing_identifier"]))

    def test_symlink_outside_root_is_not_read(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "private.py"
            outside.write_text("secret_keyword = 123\n")
            try:
                (self.root / "escape.py").symlink_to(outside)
            except OSError:
                self.skipTest("Host does not permit test symlinks")
            subprocess.run(["git", "-C", str(self.root), "add", "escape.py"], check=True, capture_output=True)
            repo = locate.Repo(self.root)
            self.assertNotIn("escape.py", repo.files)
            self.assertIn("escape.py", repo.skipped)


if __name__ == "__main__":
    unittest.main()
