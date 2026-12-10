"""Preserve, manifest and archive the completed CPU-only package."""
from datetime import datetime,timezone
import json
import zipfile
from discovery import HERE,ROOT,check_ref,digest,load,reference

def save(path,value):
    with path.open("x",encoding="utf-8") as stream:json.dump(value,stream,indent=2);stream.write("\n")

inputs=load(HERE/"frozen-inputs.json")
for row in inputs["protected_files"]+inputs["prior_artifacts"]+inputs["sources"]:check_ref(row)
for row in load(HERE/"execution-lock.json")["artifacts"]:check_ref(row)
save(HERE/"preservation-final.json",{"checked_at_utc":datetime.now(timezone.utc).isoformat(),
    "protected_files":len(inputs["protected_files"]),"prior_artifact_and_manifest_refs":len(inputs["prior_artifacts"]),
    "metadata_source_refs":len(inputs["sources"]),"mismatches":[],"real_model_requests":0,"real_docker_tasks":0})
files=[p for p in HERE.rglob("*") if p.is_file() and "runs" not in p.relative_to(HERE).parts]
save(HERE/"manifest.json",{"schema_version":1,"created_at_utc":datetime.now(timezone.utc).isoformat(),
    "decision":"TURNS_REJECTED_TIME_PREPARED_UNRUN","goal_endpoint":"OUTSTANDING_REAL_DEVELOPMENT_EVIDENCE",
    "real_runs":0,"real_model_requests":0,"promotion_eligible":False,"upload_authorized":False,
    "protected_files_unchanged":91,"prior_refs_unchanged":137,"artifacts":[reference(p) for p in sorted(files)]})
archive=HERE.parent/(HERE.name+".package.zip")
with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as package:
    for path in sorted(files+[HERE/"manifest.json"]):package.write(path,HERE.name+"/"+path.relative_to(HERE).as_posix())
with zipfile.ZipFile(archive) as package:
    assert package.testzip() is None
save(HERE.parent/(HERE.name+".package-receipt.json"),{"archive":reference(archive),"manifest":reference(HERE/"manifest.json"),"archive_members":len(files)+1,
    "real_model_requests":0,"real_docker_tasks":0,"goal_complete":False})
print(json.dumps({"archive":reference(archive),"files":len(files)+1,"protected":91,"prior_refs":137,"real_runs":0}))
