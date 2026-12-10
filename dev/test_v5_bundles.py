"""CPU unit tests for submissions/v5a-guardplus and submissions/v5b-g4edit."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
V5A = ROOT / "submissions" / "v5a-guardplus"
V5B = ROOT / "submissions" / "v5b-g4edit"


def _load_bundle_yaml(bundle_dir):
    raw = (bundle_dir / "agent.yaml").read_text(encoding="utf-8")
    raw = raw.replace("!include prompts/system.md", json.dumps((bundle_dir / "prompts/system.md").read_text(encoding="utf-8")))
    raw = raw.replace("!include configs/sampling.yaml", "\n" + "\n".join(
        "  " + ln for ln in (bundle_dir / "configs/sampling.yaml").read_text(encoding="utf-8").splitlines()
    ))
    return yaml.safe_load(raw)


class V5BundlesUnitTests(unittest.TestCase):
    def test_v5a_and_v5b_bundle_configs_and_tool_surfaces(self):
        cfg_a = _load_bundle_yaml(V5A)
        self.assertEqual(
            cfg_a["tools"],
            ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch"],
        )
        self.assertEqual(cfg_a["skills"], ["skills/verify-fix"])
        self.assertEqual(cfg_a["generate_content_config"]["thinking_config"]["thinking_budget"], 2048)
        self.assertEqual(cfg_a["generate_content_config"]["max_output_tokens"], 4096)

        cfg_b = _load_bundle_yaml(V5B)
        self.assertEqual(
            cfg_b["tools"],
            ["run_command", "read_file", "get_status", "submit_patch"],
        )
        self.assertEqual(cfg_b["skills"], ["skills/verify-fix"])
        self.assertEqual(cfg_b["generate_content_config"]["thinking_config"]["thinking_budget"], 2048)
        self.assertEqual(cfg_b["generate_content_config"]["max_output_tokens"], 4096)

    def _init_synthetic_repo(self, repo_dir: Path):
        (repo_dir / "src" / "toy_pkg").mkdir(parents=True)
        (repo_dir / "tests").mkdir(parents=True)
        (repo_dir / "src" / "toy_pkg" / "__init__.py").write_text("from .calc import compute\n", encoding="utf-8")
        (repo_dir / "src" / "toy_pkg" / "calc.py").write_text(
            "def compute(x, y):\n"
            "    if y == 0:\n"
            "        return None\n"
            "    return x + y\n",
            encoding="utf-8",
        )
        (repo_dir / "tests" / "calc_test.py").write_text(
            "from toy_pkg.calc import compute\n\n"
            "def test_compute_positive():\n"
            "    assert compute(2, 3) == 5\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo_dir, check=True, capture_output=True)
        subprocess.run(["git", "tag", "_swegemma_baseline"], cwd=repo_dir, check=True, capture_output=True)

    def test_v5a_diffcheck_no_changes_trace_pass_and_regression(self):
        diffcheck = V5A / "skills" / "verify-fix" / "scripts" / "diffcheck.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            self._init_synthetic_repo(repo)
            env = {**os.environ, "PWD": str(repo), "PYTHONPATH": f"{repo / 'src'}{os.pathsep}{repo}"}

            # Write check_issue.py BEFORE editing any source file -> NO_CHANGES + repo_trace + related_tests
            (repo / "check_issue.py").write_text(
                "from toy_pkg.calc import compute\n"
                "assert compute(5, 0) == 0, f'expected 0, got {compute(5, 0)}'\n",
                encoding="utf-8",
            )
            r1 = subprocess.run([sys.executable, str(diffcheck)], cwd=repo, env=env, capture_output=True, text=True, check=True)
            d1 = json.loads(r1.stdout)
            self.assertEqual(d1["verdict"], "NO_CHANGES")
            self.assertFalse((repo / "check_issue.py").exists())
            self.assertTrue(any("src/toy_pkg/calc.py:1 compute" in c for c in d1["repo_trace"]["called_functions"]))
            self.assertIn("tests/calc_test.py", d1["related_tests"])

            # Apply valid fix -> PASS
            (repo / "src" / "toy_pkg" / "calc.py").write_text(
                "def compute(x, y):\n"
                "    if y == 0:\n"
                "        return 0\n"
                "    return x + y\n",
                encoding="utf-8",
            )
            r2 = subprocess.run([sys.executable, str(diffcheck)], cwd=repo, env=env, capture_output=True, text=True, check=True)
            d2 = json.loads(r2.stdout)
            self.assertEqual(d2["verdict"], "PASS")
            self.assertEqual(d2["existing_tests"]["tests_run"], ["tests/calc_test.py"])
            self.assertEqual(d2["state_summary"]["edited_files"], ["src/toy_pkg/calc.py"])

            # Apply over-fix that breaks existing test -> REGRESSION
            (repo / "src" / "toy_pkg" / "calc.py").write_text(
                "def compute(x, y):\n"
                "    return 0\n",
                encoding="utf-8",
            )
            r3 = subprocess.run([sys.executable, str(diffcheck)], cwd=repo, env=env, capture_output=True, text=True, check=True)
            d3 = json.loads(r3.stdout)
            self.assertEqual(d3["verdict"], "REGRESSION", d3)
            self.assertTrue(any("test_compute_positive" in t for t in d3["existing_tests"]["newly_failing"]))

    def test_v5b_g4edit_test_guard_ast_rollback_and_one_call_edit_and_verify(self):
        g4edit = V5B / "skills" / "verify-fix" / "scripts" / "g4edit.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            self._init_synthetic_repo(repo)
            env = {**os.environ, "PWD": str(repo), "PYTHONPATH": f"{repo / 'src'}{os.pathsep}{repo}"}

            # 1. Refuse to edit test file
            r_test = subprocess.run(
                [sys.executable, str(g4edit), "--replace", "tests/calc_test.py", "assert compute(2, 3) == 5", "assert True"],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )
            d_test = json.loads(r_test.stdout)
            self.assertIn("edit_error", d_test)
            self.assertIn("Refusing to modify test file", d_test["edit_error"]["message"])

            # 2. Roll back automatically on SyntaxError
            orig_calc = (repo / "src" / "toy_pkg" / "calc.py").read_text(encoding="utf-8")
            r_syn = subprocess.run(
                [sys.executable, str(g4edit), "--replace", "src/toy_pkg/calc.py", "return None", "return ("],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )
            d_syn = json.loads(r_syn.stdout)
            self.assertIn("edit_error", d_syn)
            self.assertIn("Rolled back edit: SyntaxError", d_syn["edit_error"]["message"])
            self.assertEqual((repo / "src" / "toy_pkg" / "calc.py").read_text(encoding="utf-8"), orig_calc)

            # 3. One-call atomic edit + differential verification -> PASS and clean git status
            r_ok = subprocess.run(
                [
                    sys.executable, str(g4edit),
                    "--replace", "src/toy_pkg/calc.py", "    if y == 0:\n        return None", "    if y == 0:\n        return 0",
                    "--check-code", "from toy_pkg.calc import compute\nassert compute(5, 0) == 0\n",
                ],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )
            d_ok = json.loads(r_ok.stdout)
            self.assertEqual(d_ok["verdict"], "PASS")
            self.assertEqual(len(d_ok["edits"]), 1)
            self.assertEqual(d_ok["edits"][0]["filepath"], "src/toy_pkg/calc.py")
            # Ensure no untracked files remain in the repository
            untracked = subprocess.run(
                ["git", "ls-files", "--others", "--exclude-standard"],
                cwd=repo, capture_output=True, text=True, check=True,
            ).stdout.strip()
            self.assertEqual(untracked, "")

    def test_v5_verifiers_do_not_pass_when_existing_tests_cannot_run(self):
        for bundle in (V5A, V5B):
            for output, code in (("No module named pytest", 1), ("collection failed", 2), ("0 passed", 0)):
                with self.subTest(bundle=bundle.name, output=output), tempfile.TemporaryDirectory() as tmp:
                    repo = Path(tmp) / "repo"
                    self._init_synthetic_repo(repo)
                    fake_pytest = Path(tmp) / "fake_pytest"
                    fake_pytest.mkdir()
                    (fake_pytest / "pytest.py").write_text(
                        f"import sys\nprint({output!r})\nsys.exit({code})\n", encoding="utf-8"
                    )
                    (repo / "src/toy_pkg/calc.py").write_text(
                        "def compute(x, y):\n    return x + y if y else 0\n", encoding="utf-8"
                    )
                    (repo / "check_issue.py").write_text(
                        "from toy_pkg.calc import compute\nassert compute(5, 0) == 0\n", encoding="utf-8"
                    )
                    env = {**os.environ, "PWD": str(repo), "TMPDIR": tmp,
                           "PYTHONPATH": os.pathsep.join(map(str, (repo / "src", repo, fake_pytest)))}
                    script = bundle / "skills/verify-fix/scripts/diffcheck.py"
                    for flags in ([], ["--regression-only"]):
                        result = json.loads(subprocess.check_output(
                            [sys.executable, str(script), *flags], cwd=repo, env=env, text=True
                        ))
                        self.assertEqual(result["verdict"], "UNVERIFIED_TESTS", result)


if __name__ == "__main__":
    unittest.main()
