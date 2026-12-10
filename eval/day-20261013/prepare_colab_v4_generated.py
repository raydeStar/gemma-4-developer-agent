"""Stage one bounded, paired exact-engine study using the existing Colab runner."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
STAGE = OUT / "colab-dataset-v4"
DATASET = "raydestar/gemma-day-20261013"
LABEL = "locate-guard-heldout-20261013-attempt2-continuation"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    STAGE.mkdir(exist_ok=False)
    frozen = json.loads((OUT / "a-freeze.json").read_text())
    config = {"mode": "bench", "task_source": "heldout", "bench_dataset": DATASET,
              "tasks": ['sqlfluff_2573', 'sqlfluff_2625', 'sqlfluff_2641', 'sqlfluff_2998', 'sqlfluff_3354', 'sqlfluff_3411', 'sqlfluff_3435', 'sqlfluff_4041', 'sqlfluff_4051', 'sqlfluff_4151', 'sqlfluff_4753', 'sqlfluff_4778', 'sqlfluff_4834', 'sqlfluff_4997', 'sqlfluff_5074', 'sqlfluff_5206'], "bundles": ["v4-editguard", "v4-locate-guard"],
              "max_bench_minutes": 180, "heldout_work": "/content/heldout-runtime",
              "concurrency": 2, "task_parallel": 3, "time_scale": 1.0,
              "model_handle": "google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2",
              "note": "16 remaining declared tasks, both arms paired on one A100; scorer wall budgets, unchanged evaluator, "
                      "stall watchdog on. 240-minute total cell watchdog; at most 30 additional compute units after live rate check. "
                      "No rerun, automatic retry, competition upload or promotion."}
    (STAGE / "bench_config.json").write_text(json.dumps(config, indent=2), newline="\n")
    (OUT / "colab-config-v4.json").write_text(json.dumps(config, indent=2) + "\n")
    for name in ("bench_main_gemma.py", "bench_heldout.py", "bench_entry_gemma.py", "kaggle_image_overrides.txt"):
        shutil.copy2(ROOT / "dev/kaggle-bench/dataset" / name, STAGE / name)
    for name, key in (("v4-locate-guard", "candidate_members"), ("v4-editguard", "exact_engine_control_members")):
        for relative, expected in frozen[key].items():
            source = ROOT / "submissions" / name / relative
            assert sha(source) == expected, source
            shutil.copy2(source, STAGE / (name + "__" + relative.replace("/", "-SLASH-")))
    (STAGE / "dataset-metadata.json").write_text(json.dumps({"title": "Gemma day 20261013", "id": DATASET,
        "licenses": [{"name": "other"}], "isPrivate": True}, indent=2))
    spec = importlib.util.spec_from_file_location("bench_notebook", ROOT / "dev/colab/make_bench_notebook.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    codes = []
    for kind, source in module.CELLS:
        if kind != "code":
            continue
        source = source.replace("__LABEL__", repr(LABEL)).replace("__CONFIG__", repr(config))
        source = source.replace("__DATASET__", repr(DATASET)).replace("__WITH_ADAPTERS__", "False")
        # The dedicated study dataset holds the exact code; the held-out dataset supplies data only.
        source = source.replace("code = '/content/kaggle_input/datasets/' + heldout_dataset",
                                "code = '/content/kaggle_input/datasets/' + bench_dataset")
        codes.append(source)
    codes = codes[:-1]  # Keep the progress inspection cell separate from execution.
    members = {p.name: sha(p) for p in STAGE.iterdir() if p.name != "dataset-metadata.json"}
    check = "\n" + "\n".join([
        "import hashlib",
        "for filename, expected in " + repr(members) + ".items():",
        "    assert hashlib.sha256((K / 'datasets' / BENCH_DATASET / filename).read_bytes()).hexdigest() == expected, filename",
        "print('Exact study code and bundle hashes verified. The seals are intact.', flush=True)"])
    codes[1] += check
    parser = json.loads((ROOT / "tools/parser_repro/extraction.json").read_text())
    versions = json.loads((ROOT / "eval/colab-bench/lora-probe2-20261012/runtime-identity.json").read_text())["packages"]
    identity_code = ("import ast,hashlib,importlib.metadata as m,json; from pathlib import Path; "
                     "root=Path(m.distribution('vllm').locate_file('')); "
                     "p=root/'vllm/tool_parsers/gemma4_tool_parser.py'; source=p.read_text(); "
                     "functions={n.name:hashlib.sha256(ast.get_source_segment(source,n).encode()).hexdigest() "
                     "for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name.startswith('_parse_gemma4_')}; "
                     "print(json.dumps({'packages':{p:m.version(p) for p in " + repr(list(versions)) + "},'parser_functions':functions}))")
    codes[2] += ("\nidentity = json.loads(subprocess.check_output([PY, '-c', " + repr(identity_code) + "], text=True, "
                 "env={k:v for k,v in os.environ.items() if k != 'PYTHONPATH'}))\n"
                 "Path('/content/working/runtime-identity.json').write_text(json.dumps(identity, indent=2))\n"
                 "assert identity['packages'] == " + repr(versions) + ", 'Exact-engine package drift'\n"
                 "assert all(identity['parser_functions'].get(k) == v for k,v in " + repr(parser["functions"]) + ".items()), 'Parser artifact changed'\n")
    # A failed run must remain visible. Do not silently create a different result destination.
    codes[-1] = codes[-1].replace("    if r.returncode != 0:\n        r = subprocess.run(['kaggle', 'datasets', 'create', '-p', up, '--dir-mode', 'zip'], capture_output=True, text=True)\n", "")
    # The outer cell owns evidence upload, including setup failures and partial runs.
    begin = codes[-1].index("finally:\n    up = '/content/bench_upload'")
    end = codes[-1].index("''')", begin)
    codes[-1] = codes[-1][:begin] + "finally:\n    pass\n" + codes[-1][end:]
    codes[-1] = codes[-1].replace("stderr=subprocess.STDOUT,", "stderr=subprocess.STDOUT, start_new_session=True,")
    codes[-1] = codes[-1].replace("time.sleep(300)", "time.sleep(30)\n    if time.monotonic() - study_start > 230 * 60:\n        import signal\n        os.killpg(proc.pid, signal.SIGTERM)\n        Path('/content/time-cap.json').write_text(json.dumps({'status': 'INCOMPLETE', 'reason': '230min allocation guard'}))\n        proc.wait(timeout=30)\n        break")
    runner = """# One authorized study. No cell rerun: preserve an interrupted attempt.
import json, os, shutil, subprocess, threading, time, traceback
from pathlib import Path
from google.colab import runtime
assert not Path('/content/day-20261013-attempt.json').exists(), 'This runtime already attempted the study.'
Path('/content/day-20261013-attempt.json').write_text(json.dumps({'started': time.time(), 'label': %r}))
study_start = time.monotonic()
def stop_at_cap():
    time.sleep(240 * 60)
    print('Total allocation guard reached; releasing runtime. Partial evidence stays an incomplete study.', flush=True)
    runtime.unassign()
threading.Thread(target=stop_at_cap, daemon=True).start()
def checked_cell(source):
    result = get_ipython().run_cell(source)
    if result.error_before_exec or result.error_in_exec:
        raise RuntimeError('Study stopped at an infrastructure error; no automatic retry.')
try:
    for source in %r:
        checked_cell(source)
except BaseException:
    Path('/content/study-error.txt').write_text(traceback.format_exc())
    raise
finally:
    try:
        up = Path('/content/day-study-upload')
        dst = up / 'locate-guard-heldout-20261013-attempt2-continuation'
        dst.mkdir(parents=True, exist_ok=True)
        if Path('/content/working/bench').exists():
            shutil.copytree('/content/working/bench', dst, dirs_exist_ok=True)
        for name in ('/content/working/pip_freeze.txt', '/content/working/runtime-identity.json', '/content/bench.log', '/content/day-20261013-attempt.json', '/content/study-error.txt', '/content/time-cap.json'):
            if Path(name).exists(): shutil.copy2(name, dst)
        (up / 'dataset-metadata.json').write_text(json.dumps({'title': 'gemma-colab-bench', 'id': 'raydestar/gemma-colab-bench', 'licenses': [{'name': 'other'}]}))
        result = subprocess.run(['kaggle', 'datasets', 'version', '-p', str(up), '--dir-mode', 'zip', '-m', 'locate-guard-heldout-20261013-attempt2-continuation'], capture_output=True, text=True, timeout=180)
        print('EVIDENCE_UPLOAD', result.returncode, result.stdout[-2400:], result.stderr[-1000:], flush=True)
    finally:
        print('Bounded study finished or failed. Releasing its runtime; the meter need not linger.', flush=True)
        runtime.unassign()
""" % (LABEL, codes)
    ast.parse(runner)
    (STAGE / "launch.py").write_text(runner, encoding="utf-8")
    # No credentials embedded: the notebook uses the user's existing Colab Secret.
    boot = """import hashlib, os, subprocess, sys
from pathlib import Path
from google.colab import userdata
for name in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
    try:
        value = userdata.get(name)
        if value: os.environ[name] = value
    except Exception:
        pass
assert os.environ.get('KAGGLE_API_TOKEN') or os.environ.get('KAGGLE_KEY'), 'Existing Kaggle Colab Secret unavailable'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle'], check=True)
subprocess.run(['kaggle', 'datasets', 'download', %r, '-f', 'launch.py', '-p', '/content', '-q'], check=True)
source = Path('/content/launch.py').read_bytes()
assert hashlib.sha256(source).hexdigest() == %r
exec(compile(source, '/content/launch.py', 'exec'))
""" % (DATASET, sha(STAGE / "launch.py"))
    (OUT / "colab-boot-v4.py").write_text(boot, encoding="utf-8")
    notebook = {"nbformat": 4, "nbformat_minor": 5,
                "metadata": {"accelerator": "GPU", "colab": {"gpuType": "A100", "machine_shape": "hm"},
                             "kernelspec": {"name": "python3", "display_name": "Python 3"}},
                "cells": [{"cell_type": "markdown", "metadata": {}, "source": ["# Gemma 2026-10-13: paired locate guard\n16 remaining tasks; one completion segment; <=30 additional units. Verify live rate before running.\n"]},
                          {"cell_type": "code", "metadata": {}, "source": boot.splitlines(True), "outputs": [], "execution_count": None}]}
    (OUT / "gemma_day_20261013_v4.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    receipt = {"dataset": DATASET, "label": LABEL, "members": members, "launch_sha256": sha(STAGE / "launch.py"),
               "config": config, "budget_note": "240min cell watchdog at live rate <=7.2 CU/hr, plus <=10min startup reserve, within <=30 additional CU at the verified rate. Confirm before allocation.",
               "remaining_risks": ["The remaining 32-row schedule may not complete within cap; missing rows block gate B.",
                                   "Prompt guidance cannot prove absence of parser freeze.",
                                   "A100 concurrency differs from hosted L4x4; do not infer hosted timing from this run."]}
    (OUT / "colab-plan-v4.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"dataset": DATASET, "files": len(members), "launch_sha256": receipt["launch_sha256"]}))


if __name__ == "__main__":
    main()
