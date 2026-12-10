"""Read-only, deterministic Python localization. A map, not a prophecy."""
import ast
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

MAX_OUTPUT = 10000
MAX_ARGS = 12
TEST_PATH = re.compile(r"(^|/)(tests?|testing)(/|$)|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


def clean(args):
    """Unwrap the same stray quoting and single JSON-list item as lookup.py."""
    out = []
    for arg in args:
        arg = str(arg).strip().strip("`").strip()
        if arg.startswith("[") and arg.endswith("]"):
            try:
                items = json.loads(arg)
            except ValueError:
                items = None
            if isinstance(items, list):
                out.extend(str(x).strip().strip("`\"'").strip() for x in items)
                continue
        out.append(arg.strip("\"'").strip())
    return [a for a in out if a][:MAX_ARGS]


def tokens(text):
    """Keep whole identifiers plus snake_case, camelCase and path components."""
    out = []
    for word in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", text):
        out.append(word.lower())
        split = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", word)
        split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", split).replace("_", " ")
        out.extend(p.lower() for p in split.split() if p.lower() != word.lower())
    return out


def find_repo():
    candidates = ["/workspace", *os.environ.get("PYTHONPATH", "").split(os.pathsep),
                  os.environ.get("PWD", ""), os.getcwd()]
    for candidate in candidates:
        if candidate and (Path(candidate) / ".git").exists():
            return Path(candidate).resolve()
    raise ValueError("No Git repository found; provide the task workspace on PYTHONPATH.")


def definitions(tree, prefix=""):
    """Lookup's class/function outline and decorator-inclusive source ranges."""
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + node.name
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            yield name, node, start, node.end_lineno
            if isinstance(node, ast.ClassDef):
                yield from definitions(node, name + ".")


class Repo:
    def __init__(self, root):
        self.root = Path(root).resolve()
        result = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z", "--", "*.py"],
                                check=True, capture_output=True, timeout=5)
        self.files = {}
        self.skipped = []
        for rel in sorted(set(result.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""}):
            path = self.root / rel
            # Tracked symlinks must never turn a repository search into a host search.
            if path.is_symlink() or not path.resolve().is_relative_to(self.root):
                self.skipped.append(rel)
                continue
            try:
                self.files[rel] = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                self.skipped.append(rel)

    def rank(self, args):
        args = clean(args)
        terms = sorted(set(tokens(" ".join(re.split(r"[\s,]+", " ".join(args))))))
        phrases = sorted({a.casefold() for a in args if len(a.split()) > 1})
        counts = {rel: Counter(tokens(text) + tokens(rel) * 3)
                  for rel, text in self.files.items() if not TEST_PATH.search(rel)}
        if not counts or not terms:
            return [], terms
        df = Counter(term for count in counts.values() for term in count.keys() & set(terms))
        average = sum(sum(c.values()) for c in counts.values()) / len(counts) or 1
        ranked = []
        for rel, count in counts.items():
            length = sum(count.values())
            matches = [term for term in terms if count[term]]
            score = 0.0
            for term in matches:
                freq = count[term]
                idf = math.log(1 + (len(counts) - df[term] + .5) / (df[term] + .5))
                score += idf * freq * 2.5 / (freq + 1.5 * (.25 + .75 * length / average))
            hits = [phrase for phrase in phrases if phrase in self.files[rel].casefold()]
            score += 15 * len(hits)
            if score:
                ranked.append({"path": rel, "score": score, "matches": matches, "phrases": hits})
        return sorted(ranked, key=lambda item: (-item["score"], item["path"])), terms


def render(repo, args):
    ranked, terms = repo.rank(args)
    if not ranked:
        return "No matching tracked Python source files. Try an identifier, filename, or error-message fragment."
    out = ["TOP SOURCE FILES (BM25; exact phrase bonus; tests listed separately)"]
    for row in ranked[:5]:
        out.append(f"{row['score']:.3f}  {row['path']}  matched: {', '.join(row['matches'])}"
                   + (f"; exact phrase: {'; '.join(row['phrases'])}" if row['phrases'] else ""))
    out.append("\nSKELETONS (* marks a matching definition)")
    candidates = []
    for file_rank, row in enumerate(ranked[:3]):
        rel = row["path"]
        lines = repo.files[rel].splitlines()
        out.append(rel)
        try:
            defs = list(definitions(ast.parse(repo.files[rel])))
        except (SyntaxError, ValueError, RecursionError):
            defs = []
            out.append("  (cannot parse outline; file remains searchable)")
        used = 0
        for name, node, start, end in defs:
            name_hits = set(tokens(name)) & set(terms)
            body_hits = set(tokens("\n".join(lines[start-1:end]))) & set(terms)
            mark = "*" if name_hits else " "
            kind = "class" if isinstance(node, ast.ClassDef) else "def"
            entry = f" {mark} {start}-{end} {kind} {name}"
            if used + len(entry) < 700:
                out.append(entry)
                used += len(entry) + 1
            elif used < 800:
                out.append("  ... (remaining outline omitted; read the file if needed)")
                used = 800
            if name_hits or body_hits:
                specificity = 5 * len(name_hits) + len(body_hits)
                # A method body is more useful than duplicating its containing class.
                if isinstance(node, ast.ClassDef):
                    specificity *= .5
                candidates.append((-specificity, file_rank, start, end, rel, name))
        if not defs:
            hits = [i+1 for i, line in enumerate(lines) if set(tokens(line)) & set(terms)]
            if hits:
                start = max(1, hits[0] - 8)
                candidates.append((-1, file_rank, start, min(len(lines), start+49), rel, "text match"))
    out.append("\nSOURCE EXCERPTS (number prefix is not file text; at most 150 lines)")
    covered, names = {}, set()
    remaining, shown = 150, 0
    for _, _, start, end, rel, name in sorted(candidates):
        if shown == 3 or remaining == 0:
            break
        lines = repo.files[rel].splitlines()
        limit = min(50, remaining)
        if end-start+1 > limit:
            # Center a long definition on its strongest matching line, not on boilerplate.
            best = min(range(start, end+1), key=lambda n: (-len(set(tokens(lines[n-1])) & set(terms)), n))
            start = max(start, min(best-10, end-limit+1))
            end = min(end, start+limit-1)
        selected = set(range(start, end+1))
        if selected & covered.get(rel, set()):
            continue
        header = f"=== {rel}:{start}-{end} {name} ==="
        budget = 8500 - len("\n".join(out)) - len(header) - 2
        excerpt = []
        for n in range(start, end+1):
            line = f"{n}: {lines[n-1]}"
            if len(line)+1 > budget:
                break
            excerpt.append(line)
            budget -= len(line)+1
        if not excerpt:
            continue
        actual_end = start+len(excerpt)-1
        out.append(f"=== {rel}:{start}-{actual_end} {name} ===")
        out.extend(excerpt)
        if actual_end < end:
            out.append(f"(excerpt budget; read_file {rel} lines {actual_end+1}-{end} for the remainder)")
        remaining -= len(excerpt)
        covered.setdefault(rel, set()).update(range(start, actual_end+1))
        names.add(name.rsplit(".", 1)[-1])
        shown += 1
    out.append("\nTEST FILES mentioning shown definitions (paths only)")
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(n) for n in sorted(names)) + r")\b") if names else None
    tests = [rel for rel, source in repo.files.items() if TEST_PATH.search(rel) and pattern and pattern.search(source)]
    for rel in tests[:20]:
        if len("\n".join(out)) + len(rel) + 100 > MAX_OUTPUT:
            break
        out.append(rel)
    if not tests:
        out.append("(none found)")
    if len(tests) > 20:
        out.append(f"({len(tests)-20} additional test paths omitted)")
    # Bound whole output lines; never fabricate or clip a source line into false code.
    kept, size = [], 0
    for line in out:
        if size+len(line)+1 > MAX_OUTPUT-55:
            kept.append("(output limit; use read_file for indicated ranges)")
            break
        kept.append(line)
        size += len(line)+1
    return "\n".join(kept)


def main(args):
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    if not clean(args):
        print("Pass up to 12 identifiers, filenames, CLI words, or error-message fragments, one per argument.")
        return 0
    try:
        print(render(Repo(find_repo()), args))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Localization unavailable: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
