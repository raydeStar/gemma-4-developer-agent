"""Show Python definitions, their call sites, and file outlines in one call.

Each argument is one of:
  Name              every function, class or module-level variable called Name in the repository
  Class.method      method `method` of class `Class` (a dotted module path also works: pkg.mod.func)
  path/to/file.py   an outline of that file: imports, classes, functions and their line ranges
  path/file.py:Name Name inside that file only

For each definition it prints the file, line range and full source (long functions and classes are shortened to
a method outline), then where it is used. Names with no definition fall back to a plain text search, so error
messages and string constants work too. Read-only: nothing in the repository is changed.
"""

import ast
import json
import os
import re
import sys

MAX_OUTPUT = 10000
MAX_ARGS = 6
MAX_BODIES = 3
MAX_USES = 6
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "env", ".tox", ".nox", "build", "dist", ".eggs",
             ".mypy_cache", ".pytest_cache", "site-packages", ".ruff_cache"}
LOW_PRIORITY = re.compile(r"(^|/)(tests?|testing|docs|docs_src|examples?|benchmarks?|scripts)(/|$)|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


def find_repo():
    if os.path.isdir("/workspace/.git"):
        return "/workspace"
    # Subprocess sandboxes put the (translated) workspace on PYTHONPATH; the skill wrapper chdirs to a temp dir.
    for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) + [os.environ.get("PWD", ""), os.getcwd()]:
        if p and os.path.isdir(os.path.join(p, ".git")):
            return p
    return "/workspace"


class Repo:
    def __init__(self, root):
        self.root = root
        self.files = []
        for d, dirs, names in os.walk(root):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info"))
            for n in sorted(names):
                if n.endswith((".py", ".pyi")):
                    self.files.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
        self.files.sort(key=lambda f: (bool(LOW_PRIORITY.search(f)), f.count("/"), f))
        self._text = {}
        self._tree = {}

    def text(self, rel):
        if rel not in self._text:
            try:
                with open(os.path.join(self.root, rel), encoding="utf-8", errors="replace") as fh:
                    self._text[rel] = fh.read()
            except OSError:
                self._text[rel] = ""
        return self._text[rel]

    def tree(self, rel):
        if rel not in self._tree:
            try:
                self._tree[rel] = ast.parse(self.text(rel))
            except (SyntaxError, ValueError):
                self._tree[rel] = None
        return self._tree[rel]


def definitions(tree):
    """Yield (qualname, node) for classes, functions and module-level variables."""
    def walk(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = prefix + node.name
                yield q, node
                if isinstance(node, ast.ClassDef):
                    for item in walk(node.body, q + "."):
                        yield item
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Name):
                        yield prefix + t.id, node
            elif isinstance(node, (ast.If, ast.Try)) and not prefix:
                # Module-level `if TYPE_CHECKING:` / `try: import ... except` blocks hold real definitions too.
                blocks = [node.body, node.orelse] + ([h.body for h in node.handlers] + [node.finalbody] if isinstance(node, ast.Try) else [])
                for b in blocks:
                    for item in walk(b, prefix):
                        yield item
    if tree is not None:
        for item in walk(tree.body, ""):
            yield item


def span(node):
    start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return start, getattr(node, "end_lineno", node.lineno) or node.lineno


def signature(lines, node):
    """The def/class header as written (joined if it spans several lines)."""
    out = []
    for i in range(node.lineno - 1, min(len(lines), node.lineno + 15)):
        out.append(lines[i].strip())
        if lines[i].rstrip().endswith(":"):
            break
    sig = re.sub(r"\s+", " ", " ".join(out)).replace("( ", "(").replace(" )", ")")
    return sig if len(sig) <= 120 else sig[:110] + " ...):"


def outline(lines, body, indent):
    out = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            a, b = span(node)
            out.append(f"{indent}{a}-{b}  {signature(lines, node)}")
            if isinstance(node, ast.ClassDef) and not indent:
                out.extend(outline(lines, node.body, indent + "    "))
    return out


def show_definition(repo, rel, q, node, max_chars):
    """Full source if it fits in max_chars; otherwise a shortened view that says where the rest is."""
    lines = repo.text(rel).splitlines()
    a, b = span(node)
    kind = "class" if isinstance(node, ast.ClassDef) else "def" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else "variable"
    head = f"=== {rel} lines {a}-{b}: {kind} {q} ==="
    full = lines[a - 1:b]
    if len("\n".join(full)) <= max_chars:
        return head + "\n" + "\n".join(full)
    if kind == "class":
        first_method = next((span(x)[0] for x in node.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))), b + 1)
        body = lines[a - 1:min(first_method - 1, a + 40)]
        if len("\n".join(body)) > max_chars // 2:
            body = body[:12] + ["    # ..."]
        body.append(f"    # methods (line ranges; lookup {node.name}.<method> or read_file for a body):")
        methods = outline(lines, node.body, "    ")
        size = len("\n".join(body))
        for k, m in enumerate(methods):
            size += len(m) + 1
            if size > max_chars:
                body.append(f"    # ... {len(methods) - k} more; lookup {rel} for the full outline")
                break
            body.append(m)
        return head + "\n" + "\n".join(body)
    body, size = [], 0
    for i in range(a - 1, b):
        size += len(lines[i]) + 1
        if size > max_chars and len(body) >= 15:
            break
        body.append(lines[i])
    end = a + len(body) - 1
    if end < b:
        body.append(f"    # ... {b - end} more lines; read_file {rel} start_line {end + 1} end_line {b}")
    return head + "\n" + "\n".join(body)


def uses(repo, name, skip):
    """Call sites / references of `name` outside its definitions: (path, line, code)."""
    pat = re.compile(r"(?<![\w.])" + re.escape(name) + r"\b|\." + re.escape(name) + r"\b")
    hits = []
    for rel in repo.files:
        t = repo.text(rel)
        if name not in t:
            continue
        for i, line in enumerate(t.splitlines(), 1):
            if (rel, i) in skip or not pat.search(line):
                continue
            s = line.strip()
            if s.startswith(("#", "import ", "from ")) or re.match(r"(async\s+)?def\s+|class\s+", s):
                continue
            hits.append((rel, i, s[:110]))
    return hits


def text_search(repo, needle, limit=8):
    out = []
    for rel in repo.files:
        t = repo.text(rel)
        if needle not in t:
            continue
        for i, line in enumerate(t.splitlines(), 1):
            if needle in line:
                out.append(f"  {rel}:{i}: {line.strip()[:120]}")
                if len(out) >= limit:
                    return out
    return out


def resolve(repo, arg):
    """Return (matches, label): matches = [(rel, qualname, node)]."""
    path_filter = None
    if ":" in arg and arg.split(":", 1)[0].endswith((".py", ".pyi")):
        path_filter, arg = arg.split(":", 1)
    parts = [p for p in arg.split(".") if p]
    if not parts:
        return [], arg
    name = parts[-1]
    cands = [f for f in repo.files if name in repo.text(f) and (path_filter is None or f == path_filter or f.endswith("/" + path_filter))]
    found = []
    for rel in cands:
        for q, node in definitions(repo.tree(rel)):
            qp = q.split(".")
            if qp[-1] != name:
                continue
            if len(parts) > 1:
                # Class.method, or a dotted module path (pkg/mod.py) followed by a name.
                mod = "/".join(parts[:-1])
                in_class = len(qp) >= 2 and qp[-2] == parts[-2]
                stem = rel.rsplit(".", 1)[0]
                in_module = stem.endswith(mod) or stem.replace("/__init__", "").endswith(mod) or (
                    len(parts) > 2 and in_class and stem.endswith("/".join(parts[:-2])))
                if not (in_class or in_module):
                    continue
                found.append((rel, q, node, not in_class))
                continue
            found.append((rel, q, node, False))
    # Class matches first, then real definitions before variables; source before tests/docs (repo.files order is kept).
    found.sort(key=lambda m: (m[3], not isinstance(m[2], (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))))
    found = [m[:3] for m in found]
    return found, name


def file_outline(repo, rel):
    tree = repo.tree(rel)
    lines = repo.text(rel).splitlines()
    head = f"=== {rel}: outline ({len(lines)} lines) ==="
    if tree is None:
        return head + "\n(could not parse this file)"
    imports = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            imports.append(f"from {'.' * node.level}{node.module or ''} import " + ", ".join(a.name for a in node.names))
        elif isinstance(node, ast.Import):
            imports.append("import " + ", ".join(a.name for a in node.names))
    imp = "; ".join(imports)
    out = [head, "imports: " + (imp[:600] + " ..." if len(imp) > 600 else imp)]
    out.extend(outline(lines, tree.body, ""))
    return "\n".join(out)


def main(args):
    repo = Repo(find_repo())
    if not args:
        print(__doc__)
        return
    args = clean(args)
    notes = []
    if len(args) > MAX_ARGS:
        notes.append(f"(only the first {MAX_ARGS} arguments were looked up)")
        args = args[:MAX_ARGS]
    # Render everything in full; if that is too long, cap the largest sections so the small ones stay whole.
    sections = [render(repo, arg, MAX_OUTPUT) for arg in args]
    budget = MAX_OUTPUT - 2 * len(sections)
    if sum(len(s) for s in sections) > budget:
        cap, left = budget, sorted(len(s) for s in sections)
        for i, size in enumerate(left):
            share = budget // (len(left) - i)
            if size > share:
                cap = share
                break
            budget -= size
        sections = [s if len(s) <= cap else render(repo, arg, cap) for arg, s in zip(args, sections)]
    out = "\n\n".join(notes + sections)
    if len(out) > MAX_OUTPUT + 500:
        out = out[:MAX_OUTPUT] + "\n... (output limit reached; look up fewer names at once, or use read_file for the rest)"
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    print(out)


def clean(args):
    """The names as meant: items sometimes arrive wrapped in quotes or backticks, or as one JSON list in a single item."""
    out = []
    for a in args:
        a = a.strip().strip("`").strip()
        if a.startswith("[") and a.endswith("]"):
            try:
                items = json.loads(a)
            except ValueError:
                items = None
            if isinstance(items, list):
                out.extend(str(x).strip() for x in items)
                continue
        out.append(a.strip("\"'").strip())
    return [a for a in out if a]


def render(repo, arg, size):
    """One argument's section, aiming at no more than `size` characters."""
    rel = arg.lstrip("./")
    if rel.endswith((".py", ".pyi")) and ":" not in rel:
        match = next((f for f in repo.files if f == rel or f.endswith("/" + rel)), None)
        if not match:
            return f"=== {arg}: no such file in the repository ==="
        text = file_outline(repo, match)
        if len(text) > max(size, 1500):
            cut = text[:max(size, 1500)].rsplit("\n", 1)[0]
            last = cut.rsplit("\n", 1)[-1].split()[0].split("-")[-1]
            text = cut + f"\n... (outline cut at line {last}; read_file {match} with start_line {last} for the rest)"
        return text
    found, name = resolve(repo, arg)
    if not found:
        hits = text_search(repo, arg)
        return f"=== {arg}: no definition found; text matches ===\n" + ("\n".join(hits) if hits else "  (none)")
    room = max(1500, size - 700)  # leave room for the "used in" lines
    parts, rest = [], []
    for k, (r, q, n) in enumerate(found):
        if k < MAX_BODIES and (k == 0 or room > 800):
            parts.append(show_definition(repo, r, q, n, room))
            room -= len(parts[-1])
        else:
            rest.append(f"  {r}:{span(n)[0]}  {q}")
    if rest:
        parts.append("other definitions of " + name + ":\n" + "\n".join(rest[:10]))
    skip = set()
    for r, q, n in found:
        a, b = span(n)
        skip.update((r, i) for i in range(a, b + 1))
    hits = uses(repo, name, skip)
    src = [h for h in hits if not LOW_PRIORITY.search(h[0])]
    tests = sorted({h[0] for h in hits if re.search(r"(^|/)tests?/|test_", h[0])})
    shown = (src + [h for h in hits if h not in src])[:MAX_USES]
    line = f"used in {len(hits)} places ({len(src)} in source)" + (":" if shown else "")
    parts.append(line + "".join(f"\n  {r}:{i}: {c}" for r, i, c in shown)
                 + (f"\ntests mentioning {name}: " + ", ".join(tests[:4]) + (" ..." if len(tests) > 4 else "") if tests else ""))
    return "\n".join(parts)


if __name__ == "__main__":
    main(sys.argv[1:])
