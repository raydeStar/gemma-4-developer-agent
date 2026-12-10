"""CPU-only follow-up to contrast_pairs.py: call-economy and verify-timing contrasts on traced runs.

Reads summaries (resolved, patch, duration, tool_calls, error_message) and traces only; never test_output_tail.
Usage: python -I contrast_hops.py   (writes contrast_hops.json)
"""
import json
import os
import re
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DL = os.path.abspath(os.path.join(HERE, "..", "dev-loop"))
RUNS = [("r27", "20261014-morning/full54-v5d-return-v27/working/full54"),
        ("r5e", "full54-v5e-vs-v5d-20261015/return/working/full54"),
        ("rf6", "20261017/full54-v2fast6-vs-v2-hostedcap/evidence/working/full54"),
        ("rnt", "20261017/screen-notes-think/evidence/working/full54")]
VERDICT_RE = re.compile(r'"verdict":\s*"([A-Z_]+)"')
DEF_RE = re.compile(r'(grep|rg)\b.*\b(def|class)\b')


def obs(s):
    o = s.get("observation") or {}
    c = o.get("content", "")
    return c if isinstance(c, str) else json.dumps(c)


def hunks(patch):
    """file -> list of (start, end) original-line ranges of non-test .py hunks."""
    out, cur = defaultdict(list), None
    for line in (patch or "").splitlines():
        m = re.match(r'^diff --git a/(\S+) b/', line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r'^@@ -(\d+)(?:,(\d+))?', line)
        if m and cur and cur.endswith(".py") and "test" not in cur:
            a = int(m.group(1))
            out[cur].append((a, a + int(m.group(2) or 1)))
    return out


def walk(path):
    d = json.load(open(path, encoding="utf-8"))
    calls, ev = 0, []
    for s in d["steps"]:
        if s.get("source") != "agent":
            continue
        txt = obs(s)
        for tc in s.get("tool_calls") or []:
            calls += 1
            el = (tc.get("extra") or {}).get("elapsed_s")
            ev.append((calls, tc["function_name"], tc.get("arguments") or {}, txt, el))
    return ev


def edited(fn, a, txt):
    cmd = a.get("command", "") if fn == "run_command" else ""
    if "g4edit.py" in cmd and "--check" not in cmd and "--trace" not in cmd:
        return "NOT_APPLIED" not in txt and "APPLIED" in txt and "BudgetExceeded" not in txt
    if fn == "edit_file":
        fp = str(a.get("filepath") or "")
        return '"status": "ok"' in txt and fp.endswith(".py") and "/" in fp and "test" not in fp
    return False


def as_int(x, d):
    try:
        return int(str(x).split("+")[0])
    except (TypeError, ValueError):
        return d


def main():
    rows = []
    for lab, rel in RUNS:
        base = os.path.join(DL, *rel.split("/"))
        s = json.load(open(os.path.join(base, "summary.json"), encoding="utf-8"))
        for r in s["runs"]:
            r = {k: v for k, v in r.items() if k != "test_output_tail"}  # never read evaluator output
            p = os.path.join(base, *r["trace_path"].split("/working/")[1].split("/", 1)[1].split("/"))
            if not os.path.exists(p):
                continue
            rows.append(dict(run=lab, bundle=r["bundle"], task=r["task"], resolved=str(r["resolved"]) == "True",
                             minutes=float(r["duration_seconds"]) / 60,
                             timeout="timeout" in str(r["error_message"]).lower(),
                             patch=r.get("patch") or "", ev=walk(p)))

    def fam(b):
        return "v2" if ("budgetaware" in b or b.startswith("v2-")) else "v5"

    pass_hunks = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["resolved"]:
            for f, rg in hunks(r["patch"]).items():
                pass_hunks[r["task"]][f].extend(rg)
    out = {}
    for F in ("v5", "v2"):
        stats = []
        for r in [r for r in rows if fam(r["bundle"]) == F]:
            ev = r["ev"]
            fe = next((c for c, fn, a, t, el in ev if edited(fn, a, t)), None)
            fe_t = next((el for c, fn, a, t, el in ev if edited(fn, a, t)), None)
            hops = sum(1 for i in range(len(ev) - 1)
                       if ev[i][1] == "run_command" and DEF_RE.search(ev[i][2].get("command", ""))
                       and ev[i + 1][1] == "read_file")
            pre = [e for e in ev if fe is None or e[0] < fe]
            reads_pre = sum(1 for e in pre if e[1] == "read_file")
            greps_pre = sum(1 for e in pre if e[1] == "run_command"
                            and re.search(r'\b(grep|rg|find)\b', e[2].get("command", "")))
            verdicts = [VERDICT_RE.findall(t.replace('\\"', '"')) for c, fn, a, t, el in ev
                        if fn == "run_skill_script" and "diffcheck" in str(a.get("file_path"))]
            verdicts = [v[0] for v in verdicts if v]
            ph = pass_hunks.get(r["task"], {})
            saw_spot = None  # first call at which this run read a range that a passing run edited
            for c, fn, a, t, el in pre:
                if fn == "read_file":
                    fp = str(a.get("filepath") or "")
                    lo = as_int(a.get("start_line"), 1)
                    hi = as_int(a.get("end_line"), lo + 150) if a.get("end_line") is not None else (
                        10 ** 6 if a.get("start_line") is None else lo + 150)
                    if any(lo <= b and a0 <= hi for a0, b in ph.get(fp, [])):
                        saw_spot = c
                        break
            n = len(ev)
            stats.append(dict(task=r["task"], bundle=r["bundle"], run=r["run"], resolved=r["resolved"], calls=n,
                              minutes=round(r["minutes"], 2), timeout=r["timeout"], first_edit=fe,
                              first_edit_min=None if fe_t is None else round(fe_t / 60, 2), hops=hops,
                              reads_pre=reads_pre, greps_pre=greps_pre, verdicts=verdicts, saw_spot=saw_spot,
                              hit_cap=n >= (36 if F == "v5" else 28)))
        out[F] = stats
    json.dump(out, open(os.path.join(HERE, "contrast_hops.json"), "w", encoding="utf-8"), indent=0)

    for F, S in out.items():
        print("=====", F, len(S), "traced runs")
        ne = [s for s in S if s["first_edit"] is None and not s["resolved"]]
        print("no-source-edit failures:", len(ne), "tasks", len({s["task"] for s in ne}),
              "| hit call cap:", sum(s["hit_cap"] for s in ne), "| timeout:", sum(s["timeout"] for s in ne),
              "| median minutes:", st.median([s["minutes"] for s in ne]) if ne else None)
        cap_spare = [s for s in ne if s["hit_cap"] and not s["timeout"] and s["minutes"] < 6.0]
        print("  ...call-capped with >=2 of 8 min left:", len(cap_spare), "tasks", len({s["task"] for s in cap_spare}))
        known = [s for s in ne if s["task"] in pass_hunks]
        seen = [s for s in known if s["saw_spot"]]
        print("  ...on tasks some run solved:", len(known), "tasks", len({s["task"] for s in known}),
              "| read the spot a passing run edited:", len(seen), "tasks", len({s["task"] for s in seen}),
              "| median call first seen:", st.median([s["saw_spot"] for s in seen]) if seen else None)
        for res in (True, False):
            G = [s for s in S if s["resolved"] == res]
            print(f"  resolved={res}: n={len(G)} def-hops/run={st.mean(s['hops'] for s in G):.2f} "
                  f"greps_pre={st.mean(s['greps_pre'] for s in G):.1f} reads_pre={st.mean(s['reads_pre'] for s in G):.1f} "
                  f"first_edit_med={st.median([s['first_edit'] for s in G if s['first_edit']] or [0])} "
                  f"min/task={st.mean(s['minutes'] for s in G):.2f}")
        if F == "v5":
            fv = Counter()
            for s in S:
                if not s["verdicts"]:
                    k = "no_verify"
                elif s["verdicts"][0] == "PASS":
                    k = "first_PASS"
                elif "PASS" in s["verdicts"]:
                    k = "PASS_after_nonPASS"
                else:
                    k = "never_PASS"
                fv[(k, s["resolved"])] += 1
            for k in ("first_PASS", "PASS_after_nonPASS", "never_PASS", "no_verify"):
                a, b = fv[(k, True)], fv[(k, False)]
                print(f"  {k}: {a}/{a + b} resolved")
            fp = [s for s in S if s["verdicts"] and s["verdicts"][0] == "PASS"]
            early = [s for s in fp if s["calls"] <= 28]
            print("  first_PASS and stopped with >=8 calls left:", sum(s['resolved'] for s in early), "/", len(early),
                  "median minutes", st.median([s['minutes'] for s in early]) if early else None)
            fl = [s for s in early if not s["resolved"] and s["task"] in pass_hunks]
            print("  ...unresolved on tasks another run solved:", len(fl), sorted({s['task'] for s in fl}))


if __name__ == "__main__":
    main()
