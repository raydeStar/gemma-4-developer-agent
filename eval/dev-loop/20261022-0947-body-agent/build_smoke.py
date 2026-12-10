"""Package a synthetic agent smoke; the creation pass makes no inference calls."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile
import subprocess
import tempfile
import zipfile

OUT=Path(__file__).resolve().parent; ROOT=OUT.parents[2]

def build_fixture():
    fixture=OUT/'synthetic-v3';fixture.mkdir(exist_ok=False)
    files={'widget.py':'def clamp_widget(value):\n    return value\n',
           'tests/test_widget.py':'from widget import clamp_widget\n\ndef test_inside():\n    assert clamp_widget(5) == 5\n'}
    blob=io.BytesIO()
    with tempfile.TemporaryDirectory(prefix='gemma-synthetic-') as td:
        repo=Path(td)
        for name,source in files.items():
            p=repo/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(source,encoding='utf-8',newline='\n')
        subprocess.run(['git','init','-q',str(repo)],check=True,capture_output=True)
        subprocess.run(['git','-C',str(repo),'add','.'],check=True,capture_output=True)
        subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic Fixture','-c','user.email=synthetic@localhost','commit','-qm','Synthetic initial state'],check=True,capture_output=True)
        with tarfile.open(fileobj=blob,mode='w:gz') as tar:
            for p in sorted(repo.rglob('*')):
                if p.is_file():
                    data=p.read_bytes();info=tarfile.TarInfo(p.relative_to(repo).as_posix());info.size=len(data);info.mtime=0;tar.addfile(info,io.BytesIO(data))
    (fixture/'toy.tgz').write_bytes(blob.getvalue())
    task={'instance_id':'synthetic_widget_20261022','repo':'synthetic/body-agent','base_commit':'synthetic-initial',
          'problem_statement':'Fix clamp_widget in widget.py. It must return 0 for values below 0, 10 for values above 10, and the original value otherwise. Keep the function signature. Make only a source-code change, verify it, and submit the patch.',
          'patch':'','test_patch':'diff --git a/tests/test_widget.py b/tests/test_widget.py\n--- a/tests/test_widget.py\n+++ b/tests/test_widget.py\n@@ -2,3 +2,7 @@ from widget import clamp_widget\n \n def test_inside():\n     assert clamp_widget(5) == 5\n+\n+def test_bounds():\n+    assert clamp_widget(-3) == 0\n+    assert clamp_widget(11) == 10\n',
          'FAIL_TO_PASS':['tests/test_widget.py::test_bounds'],'PASS_TO_PASS':['tests/test_widget.py::test_inside']}
    (fixture/'task.json').write_text(json.dumps(task,indent=2))
    return fixture

if __name__=='__main__':
    fixture=OUT/'synthetic-v3'
    if not fixture.exists():fixture=build_fixture()
    files={}
    for local,dest in [(ROOT/'submissions/ext-budgetaware-v2','bundles/control'),(ROOT/'submissions/v2-locator-bodies-20261022','bundles/candidate'),(fixture,'synthetic')]:
        for p in local.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:files[dest+'/'+p.relative_to(local).as_posix()]=p.read_bytes()
    for name in ['episode.py','strict_proxy.py','smoke_remote.py']:files[name]=(OUT/name).read_bytes()
    for path in ['official/hosted-wheels-latest/swegemma-0.2.11-py3-none-any.whl','official/hosted-wheels-0.2.13/adk_submission-0.2.13-py3-none-any.whl','official/hosted-wheels-20261009/adk_eval_core-0.1.0-py3-none-any.whl']:
        files['wheels/'+Path(path).name]=(ROOT/path).read_bytes()
    files['members.json']=json.dumps({k:hashlib.sha256(v).hexdigest() for k,v in files.items()},indent=2).encode()
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in files.items():z.writestr(name,value)
    payload=base64.b64encode(blob.getvalue()).decode()
    source='''import base64, hashlib, io, json, os, subprocess, sys, zipfile
from pathlib import Path
import kaggle_benchmarks as kbench

@kbench.task(name="gemma-body-agent-smoke-20261022", description="Private synthetic official-agent readiness; no performance score.")
def body_smoke(llm) -> bool:
    # The creation pass selects a default model. Register it without any inference.
    if llm.model != "google/gemma-4-31b":
        print("REGISTRATION_ONLY "+json.dumps({"selected_model":llm.model,"model_calls":0}),flush=True)
        return False
    assert kbench.llm.model == llm.model
    root=Path("/kaggle/working/body-agent-smoke");root.mkdir(exist_ok=False)
    data=base64.b64decode(PAYLOAD_LITERAL)
    assert hashlib.sha256(data).hexdigest()==PAYLOAD_HASH_LITERAL
    with zipfile.ZipFile(io.BytesIO(data)) as z:z.extractall(root)
    for name,digest in json.loads((root/"members.json").read_text()).items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
    env=dict(os.environ,SELECTED_BENCHMARK_MODEL=llm.model,OTEL_SDK_DISABLED="true",LITELLM_LOCAL_MODEL_COST_MAP="true")
    # Pin the harness in its own environment; do not upgrade the running kbench SDK.
    venv=Path("/tmp/body-agent-smoke-env")
    subprocess.run([sys.executable,"-m","venv",str(venv)],check=True,timeout=120)
    python=str(venv/"bin/python")
    with (root/"install.log").open("w") as f:
        pip=subprocess.run([python,"-m","pip","install","--disable-pip-version-check",*map(str,(root/"wheels").glob("*.whl")),"google-adk==1.36.1","litellm==1.82.4","pytest==8.4.2","pytest-timeout"],stdout=f,stderr=subprocess.STDOUT,timeout=900)
    if pip.returncode:raise RuntimeError("Pinned smoke environment installation failed")
    with (root/"runner.log").open("w") as f:
        result=subprocess.run([python,str(root/"smoke_remote.py")],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=1500)
    summary=json.loads((root/"smoke-results.json").read_text()) if (root/"smoke-results.json").exists() else {"state":"PROCESS_ERROR","exit":result.returncode}
    print("SMOKE_RESULT "+json.dumps(summary),flush=True)
    return bool(summary.get("ready"))

body_smoke.run(kbench.llm)
'''.replace('PAYLOAD_LITERAL',repr(payload)).replace('PAYLOAD_HASH_LITERAL',repr(hashlib.sha256(blob.getvalue()).hexdigest()))
    (OUT/'smoke_benchmark.py').write_text(source,encoding='utf-8',newline='\n')
    (OUT/'smoke-binding.json').write_text(json.dumps({'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'payload_sha256':hashlib.sha256(blob.getvalue()).hexdigest(),'max_model_requests_per_arm':8,'max_combined_usd':0.25,'creation_default_model_calls':0,'execute_model':'gemma-4-31b-it','no_retries':True},indent=2))
    print('Synthetic bundle sealed; the teapot is the only thing allowed to boil twice.')
