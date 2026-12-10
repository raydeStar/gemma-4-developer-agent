"""CPU-only, read-only audit of v5c-heredit / v5d-heredit2 on the 54-task held-out panel.

Reads only run summaries (resolved flag, agent patch, durations, error_message) and agent traces.
Never reads `test_output_tail` (evaluator/hidden-test output), reference patches or hidden tests.

Usage: python -I audit_v5c.py   (writes metrics.json and tables.md next to this script)
"""
import json
import os
import re
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DL = os.path.join(ROOT, "eval", "dev-loop", "20261014-morning")
RUN_A = os.path.join(DL, "full54b-return-v25", "working", "full54")
RUN_B = os.path.join(DL, "full54-v5d-return-v27", "working", "full54")
RUN_S = os.path.join(DL, "sanity12-v5c-return-v23", "working", "sanity12")

LATE_EDIT_CALL = 27  # first successful edit at or after this call leaves <=9 calls for verify/repair
SCRATCH = re.compile(r'^(repro|reproduce|reproduction|debug|scratch|tmp|temp|check|verify|test)[\w.-]*$')
VERDICT_RE = re.compile(r'"verdict":\s*"([A-Z_]+)"')


def load_summary(base):
    d = json.load(open(os.path.join(base, "summary.json"), encoding="utf-8"))
    rows = {}
    for r in d["runs"]:
        r = {k: v for k, v in r.items() if k != "test_output_tail"}  # never look at evaluator test output
        rows[(r["bundle"], r["task"])] = r
    return rows


def patch_files(patch):
    return re.findall(r'^diff --git a/(\S+) b/', patch or "", re.M)


def is_test(p):
    b = os.path.basename(p)
    return ("tests/" in p or p.startswith("test/") or "/test/" in p or b.startswith("test_")
            or b.endswith("_test.py") or b == "conftest.py")


def is_scratch(p):
    return "/" not in p and bool(SCRATCH.match(p))


def source_files(patch):
    return [p for p in patch_files(patch) if p.endswith(".py") and not is_test(p) and not is_scratch(p)]


def hunk_ctx(patch):
    """file -> list of hunk function contexts (the text after @@ ... @@)."""
    out, cur = defaultdict(list), None
    for line in (patch or "").splitlines():
        m = re.match(r'^diff --git a/(\S+) b/', line)
        if m:
            cur = m.group(1)
        elif line.startswith("@@") and cur and not is_test(cur) and not is_scratch(cur):
            out[cur].append(line.split("@@")[-1].strip()[:60])
    return dict(out)


def obs_text(step):
    o = step.get("observation")
    if not o:
        return ""
    c = o.get("content", "")
    return c if isinstance(c, str) else json.dumps(c)


def obs_elapsed(step):
    o = step.get("observation") or {}
    return (o.get("extra") or {}).get("elapsed_s")


def analyse_trace(path):
    d = json.load(open(path, encoding="utf-8"))
    steps = d["steps"]
    t = dict(calls=0, model_s=0.0, tool_s=0.0, verify=[], verify_t=[], g4=Counter(), g4_streak=0,
             first_edit_call=None, first_edit_t=None, first_edit_file=None, edit_files=[],
             pytest_runs=0, g4check=0, g4trace=0, submit_t=None, submit_size=None, budget_exceeded=False,
             compactions=0, comp_tokens=[], prompt_max=0, other_writes=0, malformed_skill=0,
             cap_steps=0, ge2048_steps=0, llm_steps=0, install=0, last_t=0.0, step_model_s=[],
             reads=0, reads_full=0, reads_small=0, reads_repeat=0, reads_repeat_after_compaction=0,
             reads_pre_edit=0, read_hist=[], cmd_hist=set(), cmd_repeat=0, searches=0,
             first_budget_warning_call=None, comp_at_call=[])
    prev_end = None
    prev_prompt = None
    streak = 0
    for s in steps:
        ex = s.get("extra") or {}
        el = ex.get("elapsed_s")
        if s.get("source") != "agent":
            if el is not None:
                prev_end = el
            continue
        m = s.get("metrics") or {}
        if m:
            t["llm_steps"] += 1
            ct = m.get("completion_tokens") or 0
            t["comp_tokens"].append(ct)
            if ct >= 4000:
                t["cap_steps"] += 1
            if ct >= 2048:
                t["ge2048_steps"] += 1
            pt = m.get("prompt_tokens") or 0
            t["prompt_max"] = max(t["prompt_max"], pt)
            if prev_prompt is not None and prev_prompt - pt >= 1500:
                t["compactions"] += 1
                t["comp_at_call"].append(t["calls"])
            prev_prompt = pt
        if el is not None and prev_end is not None:
            dt = max(0.0, el - prev_end)
            t["model_s"] += dt
            t["step_model_s"].append(dt)
        end = el
        for tc in s.get("tool_calls") or []:
            t["calls"] += 1
            fn, a = tc["function_name"], tc.get("arguments") or {}
            txt = obs_text(s)
            oe = obs_elapsed(s)
            if oe is not None and el is not None:
                t["tool_s"] += max(0.0, oe - el)
                end = oe
            if "BudgetExceeded" in txt:
                t["budget_exceeded"] = True
            if fn == "run_skill_script":
                sk, fp = a.get("skill_name"), str(a.get("file_path"))
                if sk is None or "`" in fp:
                    t["malformed_skill"] += 1
                if sk == "g4-edit":
                    t["install"] += 1
                if "diffcheck" in fp and "BudgetExceeded" not in txt:
                    v = VERDICT_RE.findall(txt.replace('\\"', '"'))
                    t["verify"].append(v[0] if v else ("MALFORMED_CALL" if "INVALID_ARGUMENTS" in txt else "NO_VERDICT"))
                    t["verify_t"].append(oe if oe is not None else el)
            elif fn == "run_command":
                cmd = a.get("command", "")
                if "g4edit.py" in cmd:
                    if "--check" in cmd:
                        t["g4check"] += 1
                    elif "--trace" in cmd:
                        t["g4trace"] += 1
                    else:
                        out = txt.replace("\\n", "\n")
                        mfile = re.search(r'g4edit\.py\s+(\S+)', cmd)
                        f = mfile.group(1).strip("'\"") if mfile else "?"
                        if "NOT_APPLIED" in out:
                            res = "NOT_APPLIED"
                        elif "ALREADY_APPLIED" in out:
                            res = "ALREADY_APPLIED"
                        elif re.search(r'(^|")\s*APPLIED', out) or '"stdout": "APPLIED' in txt:
                            res = "APPLIED"
                        elif "BudgetExceeded" in txt:
                            res = "BUDGET"
                        else:
                            res = "OTHER"
                        t["g4"][res] += 1
                        if res == "NOT_APPLIED":
                            streak += 1
                            t["g4_streak"] = max(t["g4_streak"], streak)
                        else:
                            streak = 0
                        if res in ("APPLIED", "ALREADY_APPLIED"):
                            t["edit_files"].append(f)
                            if t["first_edit_call"] is None:
                                t["first_edit_call"], t["first_edit_t"], t["first_edit_file"] = t["calls"], oe, f
                if re.search(r'\bpytest\b', cmd):
                    t["pytest_runs"] += 1
                # non-g4 writes to non-scratch files (sed -i, python open(...,'w'), cat > src)
                if "g4edit.py" not in cmd:
                    if re.search(r'sed\s+-i', cmd) or re.search(r"open\([^)]*['\"]w['\"]", cmd) or re.search(r'git (apply|checkout)', cmd):
                        t["other_writes"] += 1
                    else:
                        for tgt in re.findall(r'cat\s+>+\s*(\S+)', cmd):
                            tgt = tgt.strip("'\"")
                            if not is_scratch(tgt) and not tgt.startswith("/tmp"):
                                t["other_writes"] += 1
            elif fn == "read_file":
                fpth = str(a.get("filepath") or a.get("file_path") or "")
                lo, hi = a.get("start_line"), a.get("end_line")
                pre_edit = t["first_edit_call"] is None
                if lo is None and hi is None:
                    t["reads_full"] += 1
                    rng = (1, 10 ** 9)
                else:
                    def _i(x, d):
                        try:
                            return int(str(x).split("+")[0])
                        except (TypeError, ValueError):
                            return d
                    lo = _i(lo, 1); hi = _i(hi, lo + 200)
                    rng = (lo, hi)
                    if hi - lo + 1 <= 15:
                        t["reads_small"] += 1
                if any(f0 == fpth and min(rng[1], r1) - max(rng[0], r0) + 1 >= 0.5 * (min(rng[1], 10**6) - rng[0] + 1)
                       for f0, r0, r1 in t["read_hist"]):
                    t["reads_repeat"] += 1
                    if t["compactions"] > 0:
                        t["reads_repeat_after_compaction"] += 1
                t["read_hist"].append((fpth, rng[0], rng[1]))
                t["reads"] += 1
                if pre_edit:
                    t["reads_pre_edit"] += 1
            if fn == "run_command":
                cmd = a.get("command", "")
                if cmd in t["cmd_hist"]:
                    t["cmd_repeat"] += 1
                t["cmd_hist"].add(cmd)
                if re.search(r'(grep|rg|find|ls)', cmd) and "g4edit" not in cmd:
                    t["searches"] += 1
            if "budget_warning" in txt and t["first_budget_warning_call"] is None:
                t["first_budget_warning_call"] = t["calls"]
            if fn == "submit_patch" and t["submit_t"] is None and "BudgetExceeded" not in txt:
                t["submit_t"] = oe
                ms = re.search(r'"patch_size":\s*(\d+)', txt)
                t["submit_size"] = int(ms.group(1)) if ms else None
        if end is not None:
            prev_end = end
            t["last_t"] = max(t["last_t"], end)
    return t


def termination(row, tr):
    em = (row.get("error_message") or "").lower()
    if "timeout" in em:
        return "timeout"
    if (row.get("tool_calls") or 0) >= 36 or (tr and tr["budget_exceeded"]):
        return "budget"
    if tr and tr["submit_t"] is not None:
        return "submitted"
    return "ended_no_submit"


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main():
    A, B, S = load_summary(RUN_A), load_summary(RUN_B), load_summary(RUN_S)
    tasks = sorted({t for (_, t) in B})
    cols = {
        "v5c_A": lambda t: A.get(("v5c-heredit", t)),
        "v5c_B": lambda t: B.get(("v5c-heredit", t)),
        "v5d_B": lambda t: B.get(("v5d-heredit2", t)),
        "eg_A": lambda t: A.get(("v4-editguard", t)),
        "v5c_S": lambda t: S.get(("v5c-heredit", t)),
        "v5a_S": lambda t: S.get(("v5a-guardplus", t)),
    }
    infra = []
    for name, rows in (("A", A), ("B", B), ("S", S)):
        for k, r in rows.items():
            if r.get("status") != "SUCCESS" or r.get("test_exit_code") not in (0, 1):
                infra.append(dict(run=name, bundle=k[0], task=k[1], status=r.get("status"),
                                  exit=r.get("test_exit_code"), err=r.get("error_message")))

    # traces for run B (both arms) and sanity v5c
    traces = {}
    for (b, t), r in list(B.items()) + [(("S:" + k[0], k[1]), v) for k, v in S.items()]:
        base = RUN_S if b.startswith("S:") else RUN_B
        rel = r["trace_path"].split("/working/")[1].split("/", 1)[1]
        p = os.path.join(base, *rel.split("/"))
        if os.path.exists(p):
            traces[(b, t)] = analyse_trace(p)

    stab = []
    for t in tasks:
        row = {"task": t}
        for c, f in cols.items():
            r = f(t)
            row[c] = None if r is None else bool(r["resolved"])
        core = [row["v5c_A"], row["v5c_B"], row["v5d_B"]]
        v5c3 = [row["v5c_A"], row["v5c_B"]] + ([row["v5c_S"]] if row["v5c_S"] is not None else [])
        row["core_solves"] = sum(core)
        row["class"] = "always" if all(core) else "never" if not any(core) else "flaky"
        row["reachable"] = any(v for k, v in row.items() if k in cols and v)
        row["v5c_runs"] = f"{sum(v5c3)}/{len(v5c3)}"
        stab.append(row)

    per = []
    for (b, t), r in B.items():
        tr = traces.get((b, t))
        src = source_files(r.get("patch"))
        allf = patch_files(r.get("patch"))
        term = termination(r, tr)
        rec = dict(bundle=b, task=t, resolved=bool(r["resolved"]), minutes=round(r["duration_seconds"] / 60, 2),
                   tool_calls=r.get("tool_calls"), llm_calls=r.get("total_llm_calls"), term=term,
                   src_files=src, scratch_in_patch=[p for p in allf if is_scratch(p)],
                   test_files_in_patch=[p for p in allf if is_test(p)], hunks=hunk_ctx(r.get("patch")))
        if tr:
            final_t = r["duration_seconds"]
            first_pass = next((tt for v, tt in zip(tr["verify"], tr["verify_t"]) if v == "PASS"), None)
            rec.update(verify=tr["verify"], last_verdict=tr["verify"][-1] if tr["verify"] else None,
                       g4=dict(tr["g4"]), g4_max_notapplied_streak=tr["g4_streak"],
                       first_edit_call=tr["first_edit_call"],
                       first_edit_min=None if tr["first_edit_t"] is None else round(tr["first_edit_t"] / 60, 2),
                       first_edit_file=tr["first_edit_file"], edit_files=sorted(set(tr["edit_files"])),
                       pytest_runs=tr["pytest_runs"], g4check=tr["g4check"], g4trace=tr["g4trace"],
                       installs=tr["install"], malformed_skill_calls=tr["malformed_skill"],
                       other_writes=tr["other_writes"],
                       submit_min=None if tr["submit_t"] is None else round(tr["submit_t"] / 60, 2),
                       submit_size=tr["submit_size"],
                       model_min=round(tr["model_s"] / 60, 2), tool_min=round(tr["tool_s"] / 60, 2),
                       after_first_pass_min=None if first_pass is None else round(max(0, final_t - first_pass) / 60, 2),
                       after_submit_min=None if tr["submit_t"] is None else round(max(0, final_t - tr["submit_t"]) / 60, 2),
                       compactions=tr["compactions"], prompt_max=tr["prompt_max"],
                       comp_tokens_med=st.median(tr["comp_tokens"]) if tr["comp_tokens"] else None,
                       comp_tokens_max=max(tr["comp_tokens"]) if tr["comp_tokens"] else None,
                       reads=tr["reads"], reads_full=tr["reads_full"], reads_small=tr["reads_small"],
                       reads_repeat=tr["reads_repeat"], reads_repeat_after_compaction=tr["reads_repeat_after_compaction"],
                       reads_pre_edit=tr["reads_pre_edit"], cmd_repeat=tr["cmd_repeat"], searches=tr["searches"],
                       first_budget_warning_call=tr["first_budget_warning_call"], comp_at_call=tr["comp_at_call"],
                       comp_tokens_all=tr["comp_tokens"], step_model_s_all=[round(x, 1) for x in tr["step_model_s"]],
                       cap_steps=tr["cap_steps"], ge2048_steps=tr["ge2048_steps"], llm_steps=tr["llm_steps"],
                       step_model_s_med=round(st.median(tr["step_model_s"]), 1) if tr["step_model_s"] else None,
                       step_model_s_p90=round(pct(tr["step_model_s"], 0.9), 1) if tr["step_model_s"] else None)
        # failure class
        if not rec["resolved"]:
            if not src:
                fc = "no_source_patch"
            else:
                lv = rec.get("last_verdict")
                fc = "wrong_fix_verified_PASS" if lv in ("PASS",) else (
                    "wrong_fix_unverified" if not rec.get("verify") else "wrong_fix_last_" + str(lv))
            rec["fail_class"] = fc
            # mutually exclusive mechanism (priority order)
            fe = rec.get("first_edit_call")
            if not src:
                mech = "M1_no_source_edit"
            elif fe is None or fe >= LATE_EDIT_CALL:
                mech = "M1_late_edit"
            elif rec.get("last_verdict") == "PASS":
                mech = "M2_false_PASS"
            elif rec.get("verify"):
                mech = "M3_verify_not_PASS_at_end"
            else:
                mech = "M4_edited_never_verified"
            rec["mechanism"] = mech
        rec["editor_loop"] = (rec.get("g4_max_notapplied_streak") or 0) >= 3
        per.append(rec)

    # sanity-run v5c per-task (for flaky comparisons)
    sanity = {}
    for (b, t), r in S.items():
        if b != "v5c-heredit":
            continue
        tr = traces.get(("S:" + b, t))
        sanity[t] = dict(resolved=bool(r["resolved"]), minutes=round(r["duration_seconds"] / 60, 2),
                         tool_calls=r.get("tool_calls"), term=termination(r, tr),
                         src_files=source_files(r.get("patch")), hunks=hunk_ctx(r.get("patch")),
                         verify=tr["verify"] if tr else None,
                         first_edit_file=tr["first_edit_file"] if tr else None,
                         first_edit_min=None if not tr or tr["first_edit_t"] is None else round(tr["first_edit_t"] / 60, 2))
    runA = {}
    for (b, t), r in A.items():
        runA[(b, t)] = dict(resolved=bool(r["resolved"]), minutes=round(r["duration_seconds"] / 60, 2),
                            tool_calls=r.get("tool_calls"), term=termination(r, None),
                            src_files=source_files(r.get("patch")), hunks=hunk_ctx(r.get("patch")),
                            err=r.get("error_message"))

    agg = aggregates(stab, per, runA)
    json.dump(dict(aggregates=agg, stability=stab, runB=per, sanity_v5c=sanity,
                   runA={f"{b}|{t}": v for (b, t), v in runA.items()}, infra=infra),
              open(os.path.join(HERE, "metrics.json"), "w", encoding="utf-8"), indent=1)
    write_tables(stab, per, sanity, runA, infra)


def aggregates(stab, per, runA):
    agg = {"stability": dict(Counter(r["class"] for r in stab)),
           "reachable": sum(r["reachable"] for r in stab)}
    xs_all = [(c, s) for r in per for c, s in zip(r.get("comp_tokens_all", []), r.get("step_model_s_all", []))]
    mx = sum(c for c, _ in xs_all) / len(xs_all)
    my = sum(s for _, s in xs_all) / len(xs_all)
    slope = sum((c - mx) * (s - my) for c, s in xs_all) / sum((c - mx) ** 2 for c, _ in xs_all)
    agg["sec_per_completion_token"] = round(slope, 4)
    agg["step_intercept_s"] = round(my - slope * mx, 2)
    for arm in ("v5c-heredit", "v5d-heredit2"):
        R = [r for r in per if r["bundle"] == arm]
        F = [r for r in R if not r["resolved"]]
        tot = sum(r["minutes"] for r in R)
        ct = [c for r in R for c in r["comp_tokens_all"]]
        ss = [x for r in R for x in r["step_model_s_all"]]
        g4 = Counter()
        for r in R:
            g4.update(r["g4"])
        fe_bins = Counter()
        fe_solved = Counter()
        for r in R:
            fe = r["first_edit_call"]
            b = "none" if fe is None else "<=10" if fe <= 10 else "11-26" if fe < LATE_EDIT_CALL else ">=27"
            fe_bins[b] += 1
            fe_solved[b] += r["resolved"]
        agg[arm] = dict(
            solved=sum(r["resolved"] for r in R),
            fail_mechanism=dict(Counter(r["mechanism"] for r in F)),
            fail_class=dict(Counter(r["fail_class"] for r in F)),
            fail_termination=dict(Counter(r["term"] for r in F)),
            pass_termination=dict(Counter(r["term"] for r in R if r["resolved"])),
            first_edit_bins={k: f"{fe_solved[k]}/{fe_bins[k]}" for k in ("<=10", "11-26", ">=27", "none")},
            verdicts=dict(Counter(v for r in R for v in r["verify"])),
            runs_with_PASS=sum("PASS" in r["verify"] for r in R),
            runs_with_PASS_solved=sum("PASS" in r["verify"] and r["resolved"] for r in R),
            fails_ran_verify=sum(any(v != "MALFORMED_CALL" for v in r["verify"]) for r in F),
            fails_ran_pytest=sum(r["pytest_runs"] > 0 for r in F),
            fails_ran_g4check=sum(r["g4check"] > 0 for r in F),
            editor=dict(g4), editor_loop_runs=[r["task"] for r in R if r["editor_loop"]],
            malformed_verify_calls=sum(r["malformed_skill_calls"] for r in R),
            reads=sum(r["reads"] for r in R), reads_full=sum(r["reads_full"] for r in R),
            reads_repeat=sum(r["reads_repeat"] for r in R),
            reads_repeat_after_compaction=sum(r["reads_repeat_after_compaction"] for r in R),
            compactions=sum(r["compactions"] for r in R),
            compactions_mean_fail=round(st.mean(r["compactions"] for r in F), 2),
            compactions_mean_pass=round(st.mean(r["compactions"] for r in R if r["resolved"]), 2),
            minutes_total=round(tot, 1), minutes_mean=round(tot / len(R), 2),
            model_share=round(sum(r["model_min"] for r in R) / tot, 3),
            tool_share=round(sum(r["tool_min"] for r in R) / tot, 3),
            after_first_pass_share=round(sum(r["after_first_pass_min"] or 0 for r in R) / tot, 3),
            after_submit_share=round(sum(r["after_submit_min"] or 0 for r in R) / tot, 3),
            completion_tokens_p50=pct(ct, .5), completion_tokens_p90=pct(ct, .9),
            completion_tokens_max=max(ct), steps_ge2048=sum(c >= 2048 for c in ct), steps=len(ct),
            step_model_s_p50=pct(ss, .5), step_model_s_p90=pct(ss, .9),
            model_time_share_steps_ge20s=round(sum(x for x in ss if x >= 20) / sum(ss), 3),
            est_min_saved_if_cap_1536=round(sum(max(0, c - 1536) for c in ct) * slope / 60, 1),
            est_min_saved_if_cap_1024=round(sum(max(0, c - 1024) for c in ct) * slope / 60, 1),
        )
    a5 = [v["minutes"] for k, v in runA.items() if k[0] == "v5c-heredit"]
    agg["v5c_A_minutes_mean"] = round(st.mean(a5), 2)
    agg["v5c_A_minutes_p50_p90"] = [round(pct(a5, .5), 2), round(pct(a5, .9), 2)]
    return agg


def write_tables(stab, per, sanity, runA, infra):
    L = []
    cls = Counter(r["class"] for r in stab)
    L.append("## Stability (core = v5c A, v5c B, v5d B)\n")
    L.append(f"always {cls['always']}, never {cls['never']}, flaky {cls['flaky']}; "
             f"reachable (any arm/run incl. editguard A and sanity12) {sum(r['reachable'] for r in stab)}\n")
    L.append("| task | v5c A | v5c B | v5d B | eg A | v5c S | v5a S | class |")
    L.append("|---|---|---|---|---|---|---|---|")
    f = lambda v: "-" if v is None else ("Y" if v else ".")
    for r in sorted(stab, key=lambda r: ({"always": 0, "flaky": 1, "never": 2}[r["class"]], r["task"])):
        L.append(f"| {r['task']} | {f(r['v5c_A'])} | {f(r['v5c_B'])} | {f(r['v5d_B'])} | {f(r['eg_A'])} | "
                 f"{f(r['v5c_S'])} | {f(r['v5a_S'])} | {r['class']} |")
    L.append("\n## Run B per-run rows (failures first)\n")
    L.append("| arm | task | res | term | mechanism | min | calls | 1st edit call/min | g4 A/N/streak | verdicts | pytest | --check | compact | model/tool min | after PASS | src files |")
    L.append("|---|" * 1 + "---|" * 15)
    for r in sorted(per, key=lambda r: (r["resolved"], r["bundle"], r["task"])):
        g = r.get("g4", {})
        L.append("| {} | {} | {} | {} | {} | {} | {} | {}/{} | {}/{}/{} | {} | {} | {} | {} | {}/{} | {} | {} |".format(
            r["bundle"][:3], r["task"], "Y" if r["resolved"] else ".", r["term"], r.get("mechanism", ""),
            r["minutes"], r["tool_calls"], r.get("first_edit_call"), r.get("first_edit_min"),
            g.get("APPLIED", 0) + g.get("ALREADY_APPLIED", 0), g.get("NOT_APPLIED", 0), r.get("g4_max_notapplied_streak"),
            ",".join(r.get("verify") or []) or "-", r.get("pytest_runs"), r.get("g4check"), r.get("compactions"),
            r.get("model_min"), r.get("tool_min"), r.get("after_first_pass_min"), ",".join(r["src_files"]) or "-"))
    open(os.path.join(HERE, "tables.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
    print(json.dumps(json.load(open(os.path.join(HERE, "metrics.json"), encoding="utf-8"))["aggregates"], indent=1))
