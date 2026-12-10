"""Build separate CPU repository environments from pinned dataset recipes; no Docker or model."""
import concurrent.futures
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone
from catalog import profiles as catalog_profiles

HERE=Path(__file__).resolve().parent
WORK=Path('/home/raydestar/gemma4-onpolicy-rebenchv2-20261013')
BASE=Path('/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011')
UV=Path('/home/raydestar/.local/bin/uv')
COMMON={'pytest':'8.3.5','pytest-mock':'3.14.0','setuptools':'75.8.0','wheel':'0.45.1',
        'build':'1.2.2.post1','hatchling':'1.27.0','hatch-vcs':'0.4.0','setuptools-scm':'8.2.0',
        'poetry-core':'2.1.2','flit-core':'3.11.0','typing-extensions':'4.16.0'}
CORE={'swegemma','adk-submission','adk-eval-core','google-adk','litellm','pydantic','pydantic-core',
      'annotated-types','typing-inspection','protobuf'}


def run(command,log,**kwargs):
    return subprocess.run(list(map(str,command)),check=True,stdout=log,stderr=subprocess.STDOUT,
                          env={**os.environ,'GIT_TERMINAL_PROMPT':'0','CUDA_VISIBLE_DEVICES':'',
                               'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'},**kwargs)


def bootstrap(name,profile):
    evidence=HERE/'env'/name;evidence.mkdir(parents=True,exist_ok=True)
    env=WORK/'envs'/name;repo=WORK/'repos'/(name+'.git')
    with (evidence/'bootstrap.log').open('x') as log:
        run(['git','clone','--bare','https://github.com/'+profile['repo']+'.git',repo],log)
        if env.exists():raise RuntimeError(f'Preserving existing environment: {env}')
        pins={};omitted=[]
        for line in (profile['requirements'] or '').splitlines():
            match=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s;]+)',line.strip())
            if not match:
                if line.strip():omitted.append(line)
                continue
            package=re.sub(r'[-_.]+','-',match[1]).lower()
            if package in CORE:continue
            pins[package]=match[2]
        pins.update(COMMON)
        requirements='\n'.join(f'{k}=={v}' for k,v in sorted(pins.items()))+'\n'
        (evidence/'requirements.in').write_text(requirements)
        (evidence/'recipe-source.json').write_text(json.dumps({'profile':profile,'omitted_non_pypi_or_editable_requirements':omitted,
            'harness_core_inherited':sorted(CORE),'common_build_and_test_pins':COMMON},indent=2)+'\n')
        run([UV,'venv','--python',BASE/'bin/python',env],log)
        site=env/'lib/python3.12/site-packages'
        (site/'_heldout_harness.pth').write_text(str(BASE/'lib/python3.12/site-packages')+'\n')
        (site/'sitecustomize.py').write_bytes((HERE/'workspace_sitecustomize.py').read_bytes())
        run([UV,'pip','install','--python',env/'bin/python','-r',evidence/'requirements.in'],log)
        (evidence/'requirements.lock').write_text(subprocess.check_output([str(UV),'pip','freeze','--python',str(env/'bin/python')],text=True))
        run([env/'bin/python','-c',"import swegemma.evaluate,adk_submission,google.adk,litellm; import importlib.metadata as m; assert [m.version(x) for x in ['swegemma','adk-submission','google-adk','litellm']]==['0.2.11','0.2.13','1.36.1','1.82.4']"],log)
        (env/'ready.json').write_text(json.dumps({'profile':name,'base':str(BASE),'recipe_source_instance':profile['recipe_source_instance']}))
    print(name+': pinned environment and source clone ready. No model at the table.',flush=True)


def main():
    for path in [WORK,WORK/'repos',WORK/'envs',HERE/'env']:path.mkdir(parents=True,exist_ok=True)
    profiles=catalog_profiles()
    names=sys.argv[1:] or list(profiles)
    failures=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(bootstrap,name,profiles[name]):name for name in names}
        for future in concurrent.futures.as_completed(jobs):
            try:future.result()
            except Exception as error:
                name=jobs[future];failures.append({'repository':name,'error':repr(error)})
                print(name+': setup failed; evidence retained. '+repr(error),flush=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    (HERE/'env'/f'bootstrap-outcomes-{stamp}.json').write_text(json.dumps({'requested':names,'failures':failures},indent=2)+'\n')
    if failures:raise SystemExit(1)


if __name__=='__main__':main()
