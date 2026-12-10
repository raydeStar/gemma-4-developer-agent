"""Synthetic M2 task: a small repo with one bug, its tests already in the tree (test_patch empty), one git commit.

Run in WSL (LF endings, real git). Writes fixture/m2synth.tgz and fixture/task.json.
"""
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = {
    'textkit/__init__.py': 'from .slug import slugify\n\n__all__ = ["slugify"]\n',
    'textkit/slug.py': '''"""URL slugs."""


def slugify(text, sep="-"):
    """Lower-case ``text`` and join its alphanumeric words with ``sep``."""
    out = []
    for ch in text.lower():
        if ch.isalnum():
            out.append(ch)
        else:
            out.append(sep)
    return "".join(out)
''',
    'textkit/numbers.py': '''def clamp(value, low, high):
    """Limit value to the closed range [low, high]."""
    return max(low, min(high, value))
''',
    'tests/__init__.py': '',
    'tests/test_slug.py': '''from textkit import slugify
from textkit.numbers import clamp


def test_simple_word():
    assert slugify("Hello") == "hello"


def test_runs_collapse():
    assert slugify("Hello,  World!") == "hello-world"


def test_strip_edges():
    assert slugify("  --Already Slugged--  ") == "already-slugged"


def test_custom_separator():
    assert slugify("Hello,  World!", sep="_") == "hello_world"


def test_empty():
    assert slugify("!!!") == ""


def test_clamp_unchanged():
    assert clamp(5, 0, 3) == 3
''',
}
TASK = {
    'instance_id': 'm2synth_slug_20261024',
    'repo': 'synthetic/textkit',
    'base_commit': 'synthetic-initial',
    'problem_statement': (
        'slugify produces repeated and trailing separators.\n\n'
        'slugify("Hello,  World!") returns "hello---world-" but should return "hello-world". Runs of '
        'non-alphanumeric characters must collapse into a single separator, and leading or trailing separators '
        'must be removed, so slugify("!!!") returns "". A custom sep (for example sep="_") must behave the same '
        'way. Keep the function signature unchanged.'),
    'hints_text': '',
    'patch': '',
    'test_patch': '',
    'FAIL_TO_PASS': ['tests/test_slug.py::test_runs_collapse', 'tests/test_slug.py::test_strip_edges',
                     'tests/test_slug.py::test_custom_separator', 'tests/test_slug.py::test_empty'],
    'PASS_TO_PASS': ['tests/test_slug.py::test_simple_word', 'tests/test_slug.py::test_clamp_unchanged'],
}


def main():
    out = HERE / 'fixture'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / 'repo'
        for rel, text in FILES.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text)
        git = ['git', '-c', 'user.name=m2', '-c', 'user.email=m2@example.invalid', '-c', 'init.defaultBranch=main']
        subprocess.run(git + ['init', '-q'], cwd=repo, check=True)
        subprocess.run(git + ['add', '.'], cwd=repo, check=True)
        subprocess.run(git + ['commit', '-q', '-m', 'initial'], cwd=repo, check=True)
        with tarfile.open(out / 'm2synth.tgz', 'w:gz') as tar:
            for path in sorted(repo.rglob('*')):
                tar.add(path, arcname=str(path.relative_to(repo)), recursive=False)
    (out / 'task.json').write_text(json.dumps(TASK, indent=2))
    print('fixture written', out)


if __name__ == '__main__':
    main()
