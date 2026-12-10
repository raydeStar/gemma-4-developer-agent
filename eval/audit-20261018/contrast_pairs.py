"""CPU-only, read-only Harness2-style contrast of flipped tasks on the full54 panel (2026-10-18).

Reads run summaries (resolved flag, agent patch, durations, tool_calls, error_message) and agent traces.
Never reads `test_output_tail` (evaluator output), reference/test patches, hidden tests or fastapi_14482
(not in this panel anyway).

Usage: python -I contrast_pairs.py   (writes contrast_metrics.json next to this script)
"""
import json
import os
import re
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DL = os.path.abspath(os.path.join(HERE, "..", "dev-loop"))

# (run label, summary dir) -- every full54 paired run on the A100 bench with a summary on disk.
RUNS = [
    ("r25", "20261014-morning/full54b-return-v25/working/full54"),
    ("r27", "20261014-morning/full54-v5d-return-v27/working/full54"),
    ("r5e", "full54-v5e-vs-v5d-20261015/return/working/full54"),
    ("r5g", "full54-v5g-vs-v5d-20261015/return/working/full54"),
    ("r5i", "full54-v5i-vs-v5d-20261015/return/working/full54"),
    ("r5j", "full54-v5j-vs-v5d-20261015/return/working/full54"),
    ("r5l", "full54-v5l-vs-budgetfit-20261016/return/working/full54"),
    ("rf6", "20261017/full54-v2fast6-vs-v2-hostedcap/evidence/working/full54"),
    ("rnt", "20261017/screen-notes-think/evidence/working/full54"),
]
FAMILY = {  # same base prompt/tools => trace contrasts are meaningful inside a family
    "v4-editguard": "v5", "v5c-heredit": "v5", "v5d-heredit2": "v5", "v5e-early": "v5", "v5g-analyzer": "v5",
    "v5i-verify": "v5", "v5j-brief": "v5", "v5l-bflimits": "v5", "ext-budgetfit-v5": "bf",
    "ext-budgetaware-v2": "v2", "ext-budgetaware-v2-rep": "v2", "v2-fast6": "v2", "v2-notes": "v2",
    "v2-think2048": "v2",
}
SCRATCH = re.compile(r'^(repro|reproduce|reproduction|debug|scratch|tmp|temp|check|verify|test|fix|error)[\w.-]*$')
VERDICT_RE = re.compile(r'"verdict":\s*"([A-Z_]+)"')


def truthy(x):
    return x is True or str(x).lower() == "true"


def is_test(p):
    b = os.path.basename(p)
    return ("tests/" in p or p.startswith("test/") or "/test/" in p or b.startswith("test_")
            or b.endswith("_test.py") or b == "conftest.py")


def is_scratch(p):
    return "/" not in p and bool(SCRATCH.match(p))


def is_source(p):
    return p.endswith(".py") and not is_test(p) and not is_scratch(p)


def patch_files(patch):
    return re.findall(r'^diff --git a/(\S+) b/', patch or "", re.M)


def obs_text(step):
    o = step.get("observation")
    if not o:
        return ""
    c = o.get("content", "")
    return c if isinstance(c, str) else json.dumps(c)


def analyse_trace(path):
    d = json.load(open(path, encoding="utf-8"))
    t = dict(calls=0, first_edit_call=None, first_edit_s=None, edits_ok=0, edit_fail=0, edit_argkey_fail=0,
             verify=[], pytest=0, compactions=0, comp_calls=[], reads=0, reads_full=0, reread=0,
             reread_after_comp=0, searches=0, scratch_writes_pre_edit=0, scratch_runs_pre_edit=0,
             git_restore=0, cap_steps=0, out_tokens=0, last_edit_call=None, budget_exceeded=False,
             pre_edit_calls_after_comp=None, notes=0, reads_test_files=0)
    read_hist = []
    prev_prompt = None
    for s in d["steps"]:
        if s.get("source") != "agent":
            continue
        m = s.get("metrics") or {}
        if m:
            ct = m.get("completion_tokens") or 0
            t["out_tokens"] += ct
            if ct >= 4000:
                t["cap_steps"] += 1
            pt = m.get("prompt_tokens") or 0
            if prev_prompt is not None and prev_prompt - pt >= 1500:
                t["compactions"] += 1
                t["comp_calls"].append(t["calls"])
            prev_prompt = pt
        if (s.get("message") or "").strip() and s.get("tool_calls"):
            t["notes"] += 1
        txt = obs_text(s)
        el = (s.get("extra") or {}).get("elapsed_s")
        for tc in s.get("tool_calls") or []:
            t["calls"] += 1
            fn, a = tc["function_name"], tc.get("arguments") or {}
            el = (tc.get("extra") or {}).get("elapsed_s", el)
            if "BudgetExceeded" in txt:
                t["budget_exceeded"] = True
            edited = None  # path of a successful source edit
            if fn == "edit_file":
                fp = str(a.get("filepath") or "")
                if '"status": "ok"' in txt:
                    if is_source(fp):
                        edited = fp
                elif "BudgetExceeded" not in txt:
                    t["edit_fail"] += 1
                    if "mandatory input parameters" in txt:
                        t["edit_argkey_fail"] += 1
            elif fn == "write_file":
                fp = str(a.get("filepath") or "")
                if '"status": "ok"' in txt and is_source(fp):
                    edited = fp
                elif '"status": "ok"' in txt and t["first_edit_call"] is None:
                    t["scratch_writes_pre_edit"] += 1
            elif fn == "run_command":
                cmd = a.get("command", "")
                if "g4edit.py" in cmd and "--check" not in cmd and "--trace" not in cmd:
                    out = txt.replace("\\n", "\n")
                    mf = re.search(r'g4edit\.py\s+(\S+)', cmd)
                    f = mf.group(1).strip("'\"") if mf else "?"
                    if "NOT_APPLIED" in out:
                        t["edit_fail"] += 1
                    elif "APPLIED" in out and "BudgetExceeded" not in txt:
                        edited = f
                elif re.search(r'cat\s+>+\s*(\S+)', cmd) and t["first_edit_call"] is None:
                    tgt = re.findall(r'cat\s+>+\s*(\S+)', cmd)[0].strip("'\"")
                    if not is_source(tgt):
                        t["scratch_writes_pre_edit"] += 1
                if re.search(r'\bpytest\b', cmd):
                    t["pytest"] += 1
                if re.search(r'git (checkout|restore|stash)', cmd):
                    t["git_restore"] += 1
                if re.search(r'\b(grep|rg|find)\b', cmd):
                    t["searches"] += 1
                if t["first_edit_call"] is None and re.search(r'python3?\s+\S*(repro|check|test_|debug|verify)', cmd):
                    t["scratch_runs_pre_edit"] += 1
            elif fn == "run_skill_script":
                fp = str(a.get("file_path"))
                if "diffcheck" in fp and "BudgetExceeded" not in txt:
                    v = VERDICT_RE.findall(txt.replace('\\"', '"'))
                    t["verify"].append(v[0] if v else "NO_VERDICT")
            elif fn == "read_file":
                fp = str(a.get("filepath") or a.get("file_path") or "")
                if is_test(fp):
                    t["reads_test_files"] += 1
                lo, hi = a.get("start_line"), a.get("end_line")
                if lo is None and hi is None:
                    t["reads_full"] += 1
                    rng = (1, 10 ** 6)
                else:
                    try:
                        lo = int(str(lo).split("+")[0]) if lo is not None else 1
                        hi = int(str(hi).split("+")[0]) if hi is not None else lo + 150
                    except ValueError:
                        lo, hi = 1, 150
                    rng = (lo, hi)
                if any(f0 == fp and min(rng[1], r1) - max(rng[0], r0) + 1 >= 0.5 * (min(rng[1], 10 ** 6) - rng[0] + 1)
                       for f0, r0, r1 in read_hist):
                    t["reread"] += 1
                    if t["compactions"]:
                        t["reread_after_comp"] += 1
                read_hist.append((fp, rng[0], rng[1]))
                t["reads"] += 1
            if edited:
                t["edits_ok"] += 1
                t["last_edit_call"] = t["calls"]
                if t["first_edit_call"] is None:
                    t["first_edit_call"], t["first_edit_s"] = t["calls"], el
    if t["comp_calls"]:
        c0 = t["comp_calls"][0]
        fe = t["first_edit_call"]
        t["edit_before_first_comp"] = fe is not None and fe <= c0
    else:
        t["edit_before_first_comp"] = None
    return t


def load():
    rows = []
    for lab, rel in RUNS:
        base = os.path.join(DL, *rel.split("/"))
        d = json.load(open(os.path.join(base, "summary.json"), encoding="utf-8"))
        for r in d["runs"]:
            r = {k: v for k, v in r.items() if k != "test_output_tail"}  # never read evaluator output
            b = r["bundle"]
            files = patch_files(r.get("patch"))
            row = dict(run=lab, bundle=b, fam=FAMILY.get(b, "?"), task=r["task"], resolved=truthy(r["resolved"]),
                       minutes=float(r["duration_seconds"]) / 60, tool_calls=int(float(r.get("tool_calls") or 0)),
                       timeout="timeout" in str(r.get("error_message") or "").lower(),
                       err=str(r.get("error_message")), src=[p for p in files if is_source(p)],
                       tests_in_patch=[p for p in files if is_test(p)],
                       scratch_in_patch=[p for p in files if is_scratch(p)],
                       patch_chars=int(float(r.get("patch_chars") or 0)))
            tp = r.get("trace_path") or ""
            if "/working/" in tp:
                p = os.path.join(base, *tp.split("/working/")[1].split("/", 1)[1].split("/"))
                if os.path.exists(p):
                    row["trace"] = analyse_trace(p)
            rows.append(row)
    return rows


def main():
    rows = load()
    by_task = defaultdict(list)
    for r in rows:
        by_task[r["task"]].append(r)
    flips = {}
    for t, rs in sorted(by_task.items()):
        out = dict(task=t)
        for fam in ("v5", "bf", "v2", "all"):
            sel = [r for r in rs if fam == "all" or r["fam"] == fam]
            out[fam] = f"{sum(r['resolved'] for r in sel)}/{len(sel)}"
        out["flip"] = 0 < sum(r["resolved"] for r in rs) < len(rs)
        flips[t] = out

    # within-task contrasts: passes vs fails of the same family, traced runs only
    feats = ["calls", "first_edit_call", "edits_ok", "edit_fail", "edit_argkey_fail", "compactions",
             "reread_after_comp", "reads_full", "searches", "pytest", "scratch_writes_pre_edit",
             "scratch_runs_pre_edit", "git_restore", "cap_steps", "out_tokens", "reads_test_files", "notes"]
    contrast = {}
    for fam in ("v5", "v2"):
        per_task = {}
        for t, rs in by_task.items():
            tr = [r for r in rs if r["fam"] == fam and "trace" in r]
            P = [r for r in tr if r["resolved"]]
            F = [r for r in tr if not r["resolved"]]
            if not P or not F:
                continue
            rec = dict(n_pass=len(P), n_fail=len(F))
            for f in feats:
                pv = [r["trace"][f] for r in P if r["trace"][f] is not None]
                fv = [r["trace"][f] for r in F if r["trace"][f] is not None]
                rec[f] = (round(st.mean(pv), 1) if pv else None, round(st.mean(fv), 1) if fv else None)
            rec["fail_no_src_edit"] = sum(1 for r in F if r["trace"]["first_edit_call"] is None)
            rec["fail_timeout"] = sum(r["timeout"] for r in F)
            rec["pass_timeout"] = sum(r["timeout"] for r in P)
            rec["fail_budget"] = sum(r["trace"]["budget_exceeded"] for r in F)
            rec["pass_budget"] = sum(r["trace"]["budget_exceeded"] for r in P)
            pfiles = set(f for r in P for f in r["src"])
            rec["fail_same_file_as_pass"] = sum(1 for r in F if r["src"] and set(r["src"]) & pfiles)
            rec["fail_other_file"] = sum(1 for r in F if r["src"] and not set(r["src"]) & pfiles)
            rec["fail_tests_in_patch"] = sum(1 for r in F if r["tests_in_patch"])
            rec["pass_minutes"] = round(st.mean(r["minutes"] for r in P), 2)
            rec["fail_minutes"] = round(st.mean(r["minutes"] for r in F), 2)
            rec["pass_verify"] = [r["trace"]["verify"] for r in P]
            rec["fail_verify"] = [r["trace"]["verify"] for r in F]
            rec["pass_ebc"] = [r["trace"]["edit_before_first_comp"] for r in P]
            rec["fail_ebc"] = [r["trace"]["edit_before_first_comp"] for r in F]
            per_task[t] = rec
        signs = {}
        for f in feats:
            c = Counter()
            for rec in per_task.values():
                p, q = rec[f]
                if p is None or q is None:
                    c["na"] += 1
                elif p > q:
                    c["pass_higher"] += 1
                elif p < q:
                    c["pass_lower"] += 1
                else:
                    c["equal"] += 1
            signs[f] = dict(c)
        contrast[fam] = dict(n_tasks=len(per_task), signs=signs, per_task=per_task)

    # summary-level (all runs incl. untraced v5g/i/j/l + budget-fit): location vs fix on flip tasks
    loc = Counter()
    loc_tasks = defaultdict(set)
    for t, rs in by_task.items():
        P = [r for r in rs if r["resolved"]]
        F = [r for r in rs if not r["resolved"]]
        if not P or not F:
            continue
        pfiles = set(f for r in P for f in r["src"])
        for r in F:
            k = ("timeout" if r["timeout"] else "no_src_patch" if not r["src"]
                 else "same_file_wrong_fix" if set(r["src"]) & pfiles else "other_file")
            loc[k] += 1
            loc_tasks[k].add(t)
    # per arm totals for reference
    arm = defaultdict(lambda: [0, 0, 0, 0.0])
    for r in rows:
        a = arm[(r["run"], r["bundle"])]
        a[0] += r["resolved"]; a[1] += 1; a[2] += r["timeout"]; a[3] += r["minutes"]
    arms = {f"{k[0]}|{k[1]}": dict(solved=v[0], n=v[1], timeouts=v[2], min_per_task=round(v[3] / v[1], 2))
            for k, v in arm.items()}
    json.dump(dict(arms=arms, flips=flips, contrast=contrast,
                   flip_fail_kinds={k: dict(runs=loc[k], tasks=len(loc_tasks[k])) for k in loc}),
              open(os.path.join(HERE, "contrast_metrics.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(arms, indent=0))
    print("flip tasks:", sum(v["flip"] for v in flips.values()), "/", len(flips))
    for fam in contrast:
        print(fam, contrast[fam]["n_tasks"], json.dumps(contrast[fam]["signs"]))
    print({k: dict(runs=loc[k], tasks=len(loc_tasks[k])) for k in loc})


if __name__ == "__main__":
    main()
