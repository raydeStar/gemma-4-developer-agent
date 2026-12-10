"""Inspect installed harness code only; rumors receive a measuring tape."""
import ast
import hashlib
import importlib.metadata
import json
from pathlib import Path
from types import SimpleNamespace

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
distribution = importlib.metadata.distribution("swegemma")
path = Path(distribution.locate_file("swegemma/tools/base.py"))
source = path.read_text()
node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "_attach_low_budget_warning")
function = ast.get_source_segment(source, node)
namespace = {"Any": object, "json": json}
exec(compile(function, str(path), "exec"), namespace)
rows = []
for cap, used in ((28, 17), (28, 18), (36, 25), (36, 26), (19, 15)):
    context = SimpleNamespace(budget=SimpleNamespace(tool_calls=cap), tool_calls_used=used)
    result = json.loads(namespace["_attach_low_budget_warning"](context, '{"status":"ok"}'))
    rows.append({"cap": cap, "used": used, "warning": result.get("budget_warning")})
assert [bool(r["warning"]) for r in rows] == [False, True, False, True, False]
runner = ROOT / "dev/loop/swegemma_hosted.py"
bench = ROOT / "dev/kaggle-bench/dataset/bench_main_gemma.py"
assert "token_threshold=14336" in runner.read_text() and "token_threshold=14336" in bench.read_text()
receipt = {"swegemma_version": distribution.version, "installed_source": str(path),
           "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "warning_cases": rows,
           "warning_finding": "Counted JSON tool responses warn when <=10 calls remain and cap>=20; not a fixed 80 percent threshold.",
           "interpretation": "28 vs 36 changes warning onset from used=26 to used=18, alongside total call budget; elapsed time is not read by this function.",
           "compaction": {"token_threshold": 14336, "verified_in": [str(runner), str(bench)],
                          "scope": "Current local and Colab runner configuration; not staff confirmation or an observed compaction trace."},
           "12b": {"state": "Keep conditional D study eligible; loading failure is not grounds for exclusion.",
                   "evidence": "Owner supplied staff correction; discussion body inaccessible through web tool. Exact wheelhouse and successful loading remain to be verified."},
           "owner_sources": ["https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748287#3537606",
                             "https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748584#3537870",
                             "https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748618#3537728"]}
(OUT / "morning-research-check.json").write_text(json.dumps(receipt, indent=2))
print(json.dumps({"warning_boundary_cases": len(rows), "source_sha256": receipt["source_sha256"], "compaction_threshold": 14336}))
