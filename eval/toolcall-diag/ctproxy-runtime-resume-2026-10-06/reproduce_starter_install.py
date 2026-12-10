"""Owned new environment; exact supplied starter pip procedure. No GPU import."""
import datetime,hashlib,json,pathlib,subprocess,sys,time
D=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-resume-2026-10-06')
OLD=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-2026-10-06')
BASE=pathlib.Path('/home/raydestar/gemma4-recon/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12')
ENV=pathlib.Path('/tmp/ctproxy-runtime-resume-2026-10-06/env')
DEADLINE=datetime.datetime.fromisoformat('2026-10-06T21:17:57+00:00')
def now():return datetime.datetime.now(datetime.timezone.utc)
def save(name,x):(D/name).write_text(json.dumps(x,indent=2),encoding='utf-8')
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(8*1024*1024):h.update(b)
 return h.hexdigest()
receipt={'label':'CT-PROXY SETUP','started_utc':now().isoformat(),'base_interpreter':str(BASE),'environment':str(ENV),'commands':[],'GPU_calls':0}
save('setup-receipt.json',receipt)
if now()>=DEADLINE:raise SystemExit('STOP: original evaluation deadline reached')
expected=json.loads((OLD/'wheelhouse-v25-download-receipt.json').read_text())['files']
wheels=[]
for r in expected:
 p=OLD/'wheelhouse-v25'/r['name'];assert digest(p)==r['sha256'],r['name'];wheels.append(str(p))
assert len(wheels)==41
receipt['all41_wheel_sha256_rechecks']='MATCH';save('setup-receipt.json',receipt)
def run(name,args,timeout=120):
 t=time.monotonic();remaining=(DEADLINE-now()).total_seconds()
 if remaining<=0:raise SystemExit('STOP: original evaluation deadline reached')
 with (D/(name+'.log')).open('w') as f:
  try:r=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,timeout=min(timeout,remaining),check=False);code=r.returncode
  except subprocess.TimeoutExpired:code='TIMEOUT'
 entry={'name':name,'exit_code':code,'elapsed_seconds':time.monotonic()-t};receipt['commands'].append(entry);save('setup-receipt.json',receipt);print(json.dumps(entry),flush=True)
 return code
assert not ENV.exists(),'Preserve existing environments; do not reuse or overwrite'
ENV.parent.mkdir(parents=True,exist_ok=True)
if run('create-isolated-env',[str(BASE),'-m','venv',str(ENV)])!=0:raise SystemExit('Environment creation blocked')
python=str(ENV/'bin/python')
# No dependency resolution, no alternative source, matching the captured cell.
command=[python,'-m','pip','install','-q','--no-deps','--force-reinstall',*wheels]
receipt['starter_command_arguments']=command;save('setup-receipt.json',receipt)
if run('starter41-install',command,timeout=600)!=0:raise SystemExit('Starter installation failed; no retry')
run('pip-check',[python,'-m','pip','check'])
run('installed-package-list',[python,'-m','pip','list','--format=json'])
run('minimal-vllm-import',[python,'-c','import vllm; print(vllm.__version__)'])
run('minimal-transformers-import',[python,'-c','import transformers; print(transformers.__version__)'])
run('minimal-compressed-tensors-import',[python,'-c','import compressed_tensors; print(compressed_tensors.__version__)'])
run('dependency-module-presence',[python,'-c','import importlib.util,json; print(json.dumps({k:bool(importlib.util.find_spec(k)) for k in ["torch","kagglehub","numpy","pydantic","requests","jinja2","packaging"]}))'])
receipt['finished_utc']=now().isoformat();receipt['status']='INSTALL_PROCEDURE_COMPLETE; DEPENDENCY_AND_IMPORT_RESULTS_RECORDED; NO_GPU_LOAD'
save('setup-receipt.json',receipt);print(json.dumps({'status':receipt['status'],'GPU_calls':0}),flush=True)
