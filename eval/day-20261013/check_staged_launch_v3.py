"""Check all nested Python before spending units; quotation marks earn their keep."""
import ast
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
STAGE = OUT / "colab-dataset-v3"
source = (STAGE / "launch.py").read_text()
tree = ast.parse(source)
loop = next(node for node in ast.walk(tree) if isinstance(node, ast.For) and isinstance(node.iter, ast.List)
            and node.iter.elts and isinstance(node.iter.elts[0], ast.Constant))
cells = ast.literal_eval(loop.iter)
assert len(cells) == 4
for index, cell in enumerate(cells):
    # Only line-leading IPython shell escapes occur in these four source cells.
    transformed = "\n".join("get_ipython().system(" + repr(line[1:]) + ")" if line.startswith("!") else line
                            for line in cell.splitlines())
    parsed = ast.parse(transformed)
    if index == 3:
        call = next(node for node in ast.walk(parsed) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and node.func.attr == "write_text"
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str) and "def watchdog" in node.args[0].value)
        ast.parse(call.args[0].value)
        assert "stall_dumps.txt" in call.args[0].value
        assert "code = '/content/kaggle_input/datasets/' + bench_dataset" in call.args[0].value
        assert "kaggle', 'datasets', 'version'" not in call.args[0].value
assert "time.sleep(150 * 60)" in source and "140 * 60" in source
assert source.count("['kaggle', 'datasets', 'version'") == 1
assert "runtime.unassign()" in source
config = json.loads((STAGE / "bench_config.json").read_text())
assert (STAGE / "bench_config.json").read_bytes() == json.dumps(config, indent=2).encode()
assert len(config["tasks"]) == 54 and len(config["bundles"]) == 2
receipt = {"nested_python_syntax": "PASS", "cells": len(cells), "config_rewrite_byte_identity": "PASS",
           "single_evidence_upload": True, "hard_cap_minutes": 150, "soft_cap_minutes": 140,
           "launch_sha256": hashlib.sha256((STAGE / "launch.py").read_bytes()).hexdigest(),
           "scope": "Static launch checks; does not prove remote runtime behavior."}
(OUT / "colab-static-check-v3.json").write_text(json.dumps(receipt, indent=2))
print(json.dumps(receipt))
