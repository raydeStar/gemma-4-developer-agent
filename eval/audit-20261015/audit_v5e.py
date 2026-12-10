"""CPU-only, read-only loss audit: v5e-early vs v5d-heredit2, paired full54 (Colab A100, Kaggle bench v29).

Reads only the run summary (resolved, agent patch, durations, error_message) and agent traces.
Never reads `test_output_tail`, reference patches or hidden tests.
Reuses analyse_trace() from audit_v5c.py for metric parity with the v5c audit.

Usage: python -I audit_v5e.py   [metrics.json]   (prints tables; optional arg dumps per-run metrics)
"""
import importlib.util
import json
import os
import re
import statistics as st
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
BASE = os.path.join(ROOT, "eval", "dev-loop", "full54-v5e-vs-v5d-20261015", "return", "working", "full54")
ARMS = ("v5d-heredit2", "v5e-early")
LOST = ("marshmallow_1524", "pvlib_1154", "pvlib_1193", "pydicom_1050")

_spec = importlib.util.spec_from_file_location("audit_v5c", os.path.join(HERE, "audit_v5c.py"))
A5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A5)

VERDICT_RE = re.compile(r'"verdict":\s*"([A-Z_]+)"')


def load_summary():
    d = json.load(open(os.path.join(BASE, "summary.json"), encoding="utf-8"))
    rows = {}
    for r in d["runs"]:
        r = {k: v for k, v in r.items() if k != "test_output_tail"}
        rows[(r["bundle"], r["task"])] = r
    return rows


def trace_path(r):
    rel = r["trace_path"].split("/working/full54/")[1]
    return os.path.join(BASE, *rel.split("/"))


def classify(fn, a, txt):
    """One event label per tool call."""
    if fn == "run_skill_script":
        sk, fp = a.get("skill_name"), str(a.get("file_path"))
        if sk == "g4-edit":
            return "install"
        if "diffcheck" in fp:
            if "BudgetExceeded" in txt:
                return "budget"
            v = VERDICT_RE.findall(txt.replace('\\"', '"'))
            return "V:" + (v[0] if v else ("MALFORMED" if "INVALID_ARGUMENTS" in txt else "NOVERDICT"))
        return "skill_other"
    if fn == "read_file":
        lo, hi = a.get("start_line"), a.get("end_line")
        return "read_full" if lo is None and hi is None else "read"
    if fn == "submit_patch":
        return "submit"
    if fn == "run_command":
        cmd = a.get("command", "")
        if "g4edit.py" in cmd:
            if "--check" in cmd or "--trace" in cmd:
                return "g4check"
            out = txt.replace("\\n", "\n")
            if "NOT_APPLIED" in out:
                return "edit_fail"
            if "ALREADY_APPLIED" in out or re.search(r'(^|")\s*APPLIED', out) or '"stdout": "APPLIED' in txt:
                return "edit"
            return "edit_other"
        m = re.match(r'\s*cat\s+>+\s*(\S+)', cmd)
        if m:
            tgt = m.group(1).strip("'\"")
            return "write_check" if A5.is_scratch(tgt) or tgt.startswith("/tmp") else "write_other"
        if re.match(r'\s*python3?\s+\S+\.py\s*$', cmd) or re.match(r'\s*python3?\s+(check|repro|debug|test|hang)', cmd):
            return "run_script"
        if re.search(r'\bpytest\b', cmd):
            return "pytest"
        if re.search(r'\b(grep|rg|find|ls)\b', cmd):
            return "search"
        return "cmd"
    return fn


def fail_cause(txt):
    """FAIL verdict: 'check_side' if the edited-code run died inside the check script itself
    (innermost traceback frame is verify_fix_check.py with a non-assertion error, e.g. ImportError/
    NameError/AttributeError in the check), else 'source_side' (assertion or repo frame)."""
    try:
        v = json.loads(json.loads(txt)["stdout"])
        tail = v["edited_code"]["output_tail"]
    except (ValueError, KeyError, TypeError):
        return "unknown"
    frames = re.findall(r'File "([^"]+)"', tail)
    errs = re.findall(r'(\w+(?:Error|Exception))', tail)
    if frames and frames[-1].endswith("verify_fix_check.py") and (not errs or errs[-1] != "AssertionError"):
        return "check_side"
    return "source_side"


def events(path):
    d = json.load(open(path, encoding="utf-8"))
    ev, prev_prompt, comp = [], None, 0
    for s in d["steps"]:
        if s.get("source") != "agent":
            continue
        m = s.get("metrics") or {}
        pt = m.get("prompt_tokens")
        if pt is not None:
            if prev_prompt is not None and prev_prompt - pt >= 1500:
                comp += 1
                ev.append(dict(kind="COMPACTION", t=(s.get("extra") or {}).get("elapsed_s")))
            prev_prompt = pt
        txt = A5.obs_text(s)
        for tc in s.get("tool_calls") or []:
            a = tc.get("arguments") or {}
            k = classify(tc["function_name"], a, txt)
            arg = a.get("command") or a.get("filepath") or a.get("file_path") or ""
            if tc["function_name"] == "read_file":
                arg = f'{arg}:{a.get("start_line")}-{a.get("end_line")}'
            e = dict(kind=k, arg=str(arg)[:90].replace("\n", " "), comp=comp,
                     t=(tc.get("extra") or {}).get("elapsed_s"))
            if k == "V:FAIL":
                e["cause"] = fail_cause(txt)
            ev.append(e)
    return ev


def reactions(ev):
    """For each verify verdict, what the agent did before its next verify/submit/end."""
    out = []
    calls = [e for e in ev if e["kind"] != "COMPACTION"]
    for i, e in enumerate(calls):
        if not e["kind"].startswith("V:"):
            continue
        v = e["kind"][2:]
        nxt = []
        term = "end"
        for f in calls[i + 1:]:
            if f["kind"].startswith("V:"):
                term = "reverify"
                break
            if f["kind"] in ("submit", "budget"):
                term = f["kind"]
                break
            nxt.append(f["kind"])
        c = Counter(nxt)
        src = c["edit"] > 0
        chk = c["write_check"] > 0
        act = ("src+check" if src and chk else "src_edit" if src else "check_only" if chk
               else "investigate_only" if nxt else "nothing")
        out.append(dict(verdict=v, cause=e.get("cause"), action=act, term=term, between=len(nxt)))
    return out


def main():
    S = load_summary()
    tasks = sorted({t for (_, t) in S})
    per = {}
    for arm in ARMS:
        for t in tasks:
            r = S[(arm, t)]
            p = trace_path(r)
            tr = A5.analyse_trace(p)
            ev = events(p)
            calls = [e for e in ev if e["kind"] != "COMPACTION"]
            kinds = [e["kind"] for e in calls]
            fe = next((i + 1 for i, k in enumerate(kinds) if k == "edit"), None)
            pre = kinds[: (fe - 1) if fe else len(kinds)]
            post_comp = [e for e in calls if e["comp"] > 0]
            per[(arm, t)] = dict(
                resolved=bool(r["resolved"]), minutes=round(r["duration_seconds"] / 60, 2),
                tool_calls=r.get("tool_calls"), term=A5.termination(r, tr),
                src_files=A5.source_files(r.get("patch")), hunks=A5.hunk_ctx(r.get("patch")),
                first_call=kinds[0] if kinds else None, installs=kinds.count("install"),
                install_idx=(kinds.index("install") + 1) if "install" in kinds else None,
                first_edit_call=fe, no_edit=fe is None,
                pre_edit_check_writes=pre.count("write_check"), pre_edit_script_runs=pre.count("run_script"),
                reads=tr["reads"], reads_full=tr["reads_full"], reads_repeat=tr["reads_repeat"],
                reads_repeat_after_compaction=tr["reads_repeat_after_compaction"],
                compactions=tr["compactions"], comp_at_call=tr["comp_at_call"],
                post_comp_calls=len(post_comp),
                post_comp_reads_searches=sum(e["kind"] in ("read", "read_full", "search") for e in post_comp),
                post_comp_edits=sum(e["kind"] == "edit" for e in post_comp),
                malformed_skill=tr["malformed_skill"], verify=tr["verify"],
                reactions=reactions(ev), edit_fail=kinds.count("edit_fail"),
                model_min=round(tr["model_s"] / 60, 2), tool_min=round(tr["tool_s"] / 60, 2),
                prompt_max=tr["prompt_max"], cap_steps=tr["cap_steps"],
                seq=[(e["kind"], e.get("arg", ""), e.get("t")) for e in ev])
    agg = {}
    for arm in ARMS:
        R = [per[(arm, t)] for t in tasks]
        fe = [r["first_edit_call"] for r in R if r["first_edit_call"]]
        bins = Counter("none" if r["first_edit_call"] is None else "<=5" if r["first_edit_call"] <= 5 else
                       "6-10" if r["first_edit_call"] <= 10 else "11-20" if r["first_edit_call"] <= 20 else ">20"
                       for r in R)
        rx = Counter((x["verdict"], x["action"]) for r in R for x in r["reactions"])
        rterm = Counter((x["verdict"], x["term"]) for r in R for x in r["reactions"])
        agg[arm] = dict(
            solved=sum(r["resolved"] for r in R), n=len(R),
            first_call=dict(Counter(r["first_call"] for r in R)),
            installs_total=sum(r["installs"] for r in R), multi_install=sum(r["installs"] > 1 for r in R),
            first_edit_median=st.median(fe), first_edit_mean=round(st.mean(fe), 2), first_edit_bins=dict(bins),
            no_edit=sum(r["no_edit"] for r in R),
            pre_edit_check_writes=sum(r["pre_edit_check_writes"] for r in R),
            runs_with_pre_edit_check=sum(r["pre_edit_check_writes"] > 0 for r in R),
            reads=sum(r["reads"] for r in R), reads_full=sum(r["reads_full"] for r in R),
            runs_with_full_read=sum(r["reads_full"] > 0 for r in R),
            reads_repeat=sum(r["reads_repeat"] for r in R),
            reads_repeat_after_compaction=sum(r["reads_repeat_after_compaction"] for r in R),
            compactions=sum(r["compactions"] for r in R), runs_compacted=sum(r["compactions"] > 0 for r in R),
            post_comp_calls=sum(r["post_comp_calls"] for r in R),
            post_comp_reads_searches=sum(r["post_comp_reads_searches"] for r in R),
            post_comp_edits=sum(r["post_comp_edits"] for r in R),
            malformed_skill=sum(r["malformed_skill"] for r in R),
            verify_calls=sum(len(r["verify"]) for r in R), runs_verified=sum(bool(r["verify"]) for r in R),
            verdicts=dict(Counter(v for r in R for v in r["verify"])),
            last_verdict=dict(Counter(r["verify"][-1] if r["verify"] else "none" for r in R)),
            reaction=dict(sorted(((f"{v}|{a}", n) for (v, a), n in rx.items()))),
            fail_cause_action=dict(Counter(f"{x['cause']}|{x['action']}|{x['term']}" for r in R
                                           for x in r["reactions"] if x["verdict"] == "FAIL")),
            reaction_term=dict(sorted(((f"{v}|{a}", n) for (v, a), n in rterm.items()))),
            term=dict(Counter(r["term"] for r in R)),
            tool_calls_mean=round(st.mean(r["tool_calls"] for r in R), 2),
            minutes_mean=round(st.mean(r["minutes"] for r in R), 2),
            minutes_total=round(sum(r["minutes"] for r in R), 1),
            model_min_mean=round(st.mean(r["model_min"] for r in R), 2),
            tool_min_mean=round(st.mean(r["tool_min"] for r in R), 2),
            edit_fail=sum(r["edit_fail"] for r in R), cap_steps=sum(r["cap_steps"] for r in R),
            solved_by_first_edit_bin={b: sum(r["resolved"] for r in R if (
                "none" if r["first_edit_call"] is None else "<=5" if r["first_edit_call"] <= 5 else
                "6-10" if r["first_edit_call"] <= 10 else "11-20" if r["first_edit_call"] <= 20 else ">20") == b)
                for b in bins})
    flips = [t for t in tasks if per[(ARMS[0], t)]["resolved"] != per[(ARMS[1], t)]["resolved"]]
    out = dict(aggregates=agg, flips=flips,
               per={f"{a}|{t}": v for (a, t), v in per.items()})
    if len(sys.argv) > 1:  # optional metrics dump path (kept outside the repo by default)
        json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
    print(json.dumps(agg, indent=1))
    print("flips", flips)
    print("\nper-task paired (v5d | v5e): solved, calls, first_edit, compactions, verdicts")
    for t in tasks:
        a, b = per[(ARMS[0], t)], per[(ARMS[1], t)]
        print(f"{t:18s} {int(a['resolved'])} {a['tool_calls']:>2} fe={a['first_edit_call']} c={a['compactions']} "
              f"{','.join(a['verify'])[:40]:40s} | {int(b['resolved'])} {b['tool_calls']:>2} fe={b['first_edit_call']} "
              f"c={b['compactions']} {','.join(b['verify'])[:40]}")


if __name__ == "__main__":
    main()
