"""Install /tmp/locate.py (and nothing else), then print how to use it through run_command.

Takes no arguments. The run_skill_script wrapper runs this file from a temporary directory that is
deleted afterwards, so nothing here uses a relative path. The locator source is embedded below so
the skill has exactly one runnable script.
"""
import os
import subprocess

LOCATE_SRC = r'''#!/usr/bin/env python3
"""locate.py: rank source files and enclosing symbols for identifiers/messages from an issue.

Usage (one run_command call): python3 /tmp/locate.py "name1 name2 'exact message text'"
Stdlib only, Python 3.8+. Reads the repository at /workspace (absolute); never writes anything.
"""
import ast
import math
import os
import re
import shlex
import subprocess
import sys

LIMIT = 3000
TOP_FILES = 4
MAX_TERMS = 12
STOP = set("""
a an and are as at be but by can do does for from has have if in is it its not of on or so that the
then this to was were when which while with without should would could will error errors exception
issue bug fix fails failed failing raise raises raised return returns returned true false none null
self cls args kwargs value values data test tests get set new old type types name names obj object
list dict str int float bool call calls file files line lines code python import def class
""".split())
TEXT_EXT = {".rst", ".md", ".txt", ".po", ".pot", ".html", ".svg", ".json", ".csv", ".ipynb", ".lock"}


def workspace():
    if os.path.isdir("/workspace/.git") or os.path.isfile("/workspace/.git"):
        return "/workspace"
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True).stdout.strip()
    except Exception:
        top = ""
    return top or os.getcwd()


def parse_terms(argv):
    raw = " ".join(argv)
    try:
        parts = shlex.split(raw)
    except ValueError:
        parts = raw.split()
    terms = []

    def add(t):
        t = t.strip().strip(".,;:()[]{}<>`\"'")
        if len(t) < 3 or t.lower() in STOP or t in terms:
            return
        if " " not in t and not re.search(r"[A-Za-z_]", t):
            return
        terms.append(t)

    for p in parts:
        if " " in p.strip():
            add(p)
            continue
        add(p)
        if "." in p.strip("."):
            segs = [s for s in re.split(r"[.]", p) if s]
            if segs:
                add(segs[-1].rstrip("()"))
        if p.endswith("()"):
            add(p[:-2])
    return terms[:MAX_TERMS]


def is_test(path):
    parts = path.lower().split("/")
    base = parts[-1]
    if "tests" in parts[:-1] or (len(parts) > 1 and parts[0] in ("test", "testing")):
        return True
    return base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py"


def grep(ws, term):
    try:
        out = subprocess.run(["git", "-C", ws, "grep", "-n", "-I", "-F", "-e", term, "--"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             universal_newlines=True, errors="replace", timeout=60).stdout
    except Exception:
        return []
    hits = []
    for row in out.splitlines():
        bits = row.split(":", 2)
        if len(bits) == 3 and bits[1].isdigit():
            hits.append((bits[0], int(bits[1]), bits[2]))
    return hits


def phrase_fallback(term):
    """For a message with format placeholders, return its longest literal fragment."""
    frags = re.split(r"%[-#0-9.]*[a-zA-Z]|\{[^}]*\}|['\"`:]", term)
    frags = sorted((f.strip() for f in frags), key=len, reverse=True)
    if frags and len(frags[0]) >= 10 and frags[0] != term:
        return frags[0]
    return None


def symbols(source):
    """List (start, end, kind, qualname) for every def/class, outermost first."""
    tree = ast.parse(source)
    found = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(child, ast.ClassDef) else "def"
                start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                end = getattr(child, "end_lineno", None) or child.lineno
                qual = prefix + child.name
                found.append((start, end, kind, qual))
                walk(child, qual + ".")
            else:
                walk(child, prefix)

    walk(tree, "")
    return found


def innermost(syms, line):
    best = None
    for s in syms:
        if s[0] <= line <= s[1] and (best is None or s[1] - s[0] <= best[1] - best[0]):
            best = s
    return best


def clip(text, n=110):
    text = text.strip()
    return text if len(text) <= n else text[:n - 3] + "..."


def main(argv):
    ws = workspace()
    terms = parse_terms(argv)
    if not terms:
        print("NO_TERMS: pass identifiers and exact messages from the issue in one quoted string.")
        return 0
    per_term = {}
    for t in terms:
        hits = grep(ws, t)
        if not hits and " " in t:
            alt = phrase_fallback(t)
            if alt:
                hits = grep(ws, alt)
        per_term[t] = hits
    files = {}
    test_files = {}
    for t, hits in per_term.items():
        for path, line, text in hits:
            bucket = test_files if is_test(path) else files
            entry = bucket.setdefault(path, {"terms": set(), "hits": []})
            entry["terms"].add(t)
            entry["hits"].append((line, t, text))
    pool = files or test_files
    out = ["workspace " + ws + "  terms: " + " | ".join(terms)]
    missing = [t for t, h in per_term.items() if not h]
    if missing:
        out.append("no hits: " + " | ".join(missing))
    if not pool:
        out.append("NO_HITS: try one different exact identifier from the issue.")
        print("\n".join(out))
        return 0
    if not files:
        out.append("(only test files mention these terms)")

    def defs(path, entry):
        n = 0
        for _, t, text in entry["hits"]:
            word = re.escape(t.split(".")[-1])
            if re.match(r"\s*(async\s+def|def|class)\s+" + word + r"\b", text) or re.match(word + r"\s*=", text):
                n += 1
        return n

    ranked = sorted(pool.items(), key=lambda kv: (
        -len(kv[1]["terms"]), os.path.splitext(kv[0])[1].lower() in TEXT_EXT,
        -defs(*kv), -len(kv[1]["hits"]), kv[0]))
    best_hint = None
    for path, entry in ranked[:TOP_FILES]:
        hits = sorted(set(entry["hits"]))
        out.append("")
        out.append("%s  (%d terms, %d hits)" % (path, len(entry["terms"]), len(hits)))
        groups = None
        if path.endswith(".py"):
            try:
                with open(os.path.join(ws, path), encoding="utf-8", errors="replace") as fh:
                    syms = symbols(fh.read())
                groups = {}
                for line, t, text in hits:
                    sym = innermost(syms, line)
                    key = sym if sym else (0, 0, "module", "<module>")
                    g = groups.setdefault(key, {"terms": set(), "lines": {}})
                    g["terms"].add(t)
                    g["lines"].setdefault(line, text)
            except (SyntaxError, ValueError, OSError, RecursionError):
                groups = None
        if groups is None:
            lines = {}
            for line, t, text in hits:
                lines.setdefault(line, text)
            for line in sorted(lines)[:6]:
                out.append("  %d: %s" % (line, clip(lines[line])))
            if best_hint is None:
                first = sorted(lines)[0]
                best_hint = (path, max(1, first - 20), first + 40)
            continue
        order = sorted(groups.items(), key=lambda kv: (-len(kv[1]["terms"]), kv[0][2] == "module",
                                                         -len(kv[1]["lines"]), kv[0][0]))
        for (start, end, kind, qual), g in order[:4]:
            hit_lines = sorted(g["lines"])
            if kind == "module":
                span = "L%d-%d" % (hit_lines[0], hit_lines[-1])
            else:
                span = "L%d-%d" % (start, end)
            out.append("  %s %s %s  [%s]" % (span, kind, qual, ", ".join(sorted(g["terms"]))))
            for line in hit_lines[:3]:
                out.append("    %d: %s" % (line, clip(g["lines"][line])))
            if best_hint is None:
                if kind == "module" or end - start > 120:
                    lo = max(1, hit_lines[0] - 30)
                    best_hint = (path, lo, lo + 90)
                else:
                    best_hint = (path, start, end)
    tests = sorted(test_files.items(), key=lambda kv: (-len(kv[1]["terms"]), -len(kv[1]["hits"]), kv[0]))
    if files and tests:
        out.append("")
        out.append("tests: " + ", ".join(p for p, _ in tests[:3]))
    if best_hint:
        out.append("")
        out.append("next: read_file %s start_line=%d end_line=%d, then edit." % best_hint)
    text = "\n".join(out)
    if len(text) > LIMIT:
        tail = "\n...(truncated)\n" + (out[-1] if best_hint else "")
        text = text[:LIMIT - len(tail)].rsplit("\n", 1)[0] + tail
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
'''


def inside_repository(path, workspace):
    if path == workspace or path.startswith(workspace + os.sep):
        return True
    try:
        return subprocess.run(['git', '-C', path, 'rev-parse', '--is-inside-work-tree'],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.strip() == b'true'
    except Exception:
        return False


def main():
    # PWD stays the workspace (bash exports it) although the wrapper chdir()s into its temp dir.
    workspace = os.path.realpath(os.environ.get('PWD') or '/workspace')
    # The subprocess bench maps /tmp in run_command to $TMPDIR; in the scorer's container both are /tmp.
    target = os.path.realpath(os.environ.get('TMPDIR') or '/tmp')
    if inside_repository(target, workspace):
        target = '/tmp'  # never install inside the repository, where it would join the patch
    os.makedirs(target, exist_ok=True)
    destination = os.path.join(target, 'locate.py')
    with open(destination, 'w', encoding='utf-8') as handle:
        handle.write(LOCATE_SRC)
    os.chmod(destination, 0o755)
    print('INSTALLED /tmp/locate.py. Next, one run_command call:\n'
          'python3 /tmp/locate.py "Identifier1 module.func_name \'exact error message\'"\n'
          'It ranks files and enclosing functions/classes with line ranges; then read only the top range.')


main()
