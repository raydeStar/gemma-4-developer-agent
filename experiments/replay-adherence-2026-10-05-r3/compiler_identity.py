import importlib.util,sys,json,importlib.metadata
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
source=ROOT/"experiments/runtime-contract-2026-10-03/probe.py"
spec=importlib.util.spec_from_file_location("identity_cpu",source);module=importlib.util.module_from_spec(spec)
with patch.object(sys,"argv",[str(source),"--profile","v28","--receipt","unused.json"]):spec.loader.exec_module(module)
import adk_submission,swegemma,google.adk
result={"kind":"CPU_IMPORT_IDENTITY","versions":{name:importlib.metadata.version(name) for name in ["adk-submission","swegemma","google-adk","litellm"]},"bridge_module":adk_submission.__file__,"tools_module":swegemma.__file__,"adk_module":google.adk.__file__,"inference_requests":0,"blocked_operations":module.blocked_operations}
assert result["versions"]["adk-submission"]=="0.2.12"
with (HERE/"compiler-identity-receipt.json").open("x",encoding="utf-8") as f:json.dump(result,f,indent=2);f.write("\n")
print(json.dumps(result))
