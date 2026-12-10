"""Portable held-out environments and patch-only bench execution; imports no model code."""
from __future__ import annotations
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time


def data_directory(config, input_root):
    source=config.get('task_source','competition')
    if source=='competition':
        return Path(input_root)/'competitions/gemma-4-developer-agent'
    if source!='heldout':
        raise ValueError(f'Unknown task_source: {source}')
    directory=Path(config.get('heldout_dir') or Path(input_root)/'datasets/raydestar/gemma-heldout')
    # Kaggle unwraps heldout.tar into heldout/, above the archive's own heldout/.
    candidates=(directory,directory/'heldout',directory/'heldout/heldout')
    def existing():
        matches=[path for path in candidates if (path/'tasks.jsonl').is_file()]
        if len(matches)>1:
            raise ValueError('Ambiguous held-out data roots; select heldout_dir explicitly')
        return matches[0] if matches else None
    extracted=existing()
    if extracted is not None:return extracted
    archive=directory/'heldout.tar'
    if not archive.is_file():
        raise FileNotFoundError(f'No held-out tasks.jsonl or heldout.tar under {directory}')
    with tarfile.open(archive) as tar:
        tar.extractall(directory,filter='data')
    extracted=existing()
    if extracted is None:
        raise ValueError('Held-out archive contains no supported tasks.jsonl layout')
    return extracted


def run(command, log=None, **kwargs):
    return subprocess.run(list(map(str,command)),check=True,stdout=log,stderr=subprocess.STDOUT if log else None,**kwargs)


def site_packages(python):
    return json.loads(subprocess.check_output([str(python),'-c',
        'import json,sys; print(json.dumps([p for p in sys.path if "site-packages" in p]))'],text=True))


SHIM_LOADER='pth-v2'
_CHILD_VENV_HOOK="""
try:
    import venv
    _shim_dir = str(Path(__file__).resolve().parent)
    _orig_post_setup = venv.EnvBuilder.post_setup
    if not getattr(_orig_post_setup, '_heldout_shim_wrapped', False):
        def _post_setup(self, context):
            _orig_post_setup(self, context)
            for sp in Path(context.env_dir).glob('**/site-packages'):
                if sp.is_dir():
                    (sp / '_zzz_heldout_src_shim.pth').write_text(
                        f'{_shim_dir}\\nimport _heldout_src_shim\\n', encoding='utf-8'
                    )
        _post_setup._heldout_shim_wrapped = True
        venv.EnvBuilder.post_setup = _post_setup
except Exception:
    pass
"""


def install_shim(data, site):
    """Load the src-layout shim from a .pth line and propagate it into child sandbox venvs.

    Ubuntu's python3.12 (the Colab base) ships /usr/lib/python3.12/sitecustomize.py, which
    precedes site-packages and shadows ours, so src-layout repos (sqlfluff, marshmallow)
    failed to import on Colab. Further, SubprocessManager.start() creates a fresh sandbox venv
    and links host site-packages via directory lines in _host_env.pth, which do not execute
    .pth imports. Propagate _zzz_heldout_src_shim.pth into child venvs on creation.
    """
    text=(data/'workspace_sitecustomize.py').read_text(encoding='utf-8')
    text=text.replace("for entry in os.environ.get('PYTHONPATH', '').split(os.pathsep):",
                      "for entry in reversed(os.environ.get('PYTHONPATH', '').split(os.pathsep)):")
    if '_zzz_heldout_src_shim.pth' not in text:
        text=text.rstrip()+'\n'+_CHILD_VENV_HOOK
    (site/'sitecustomize.py').write_text(text,encoding='utf-8')
    (site/'_heldout_src_shim.py').write_text(text,encoding='utf-8')
    (site/'_heldout_src_shim.pth').write_text('import _heldout_src_shim\n',encoding='utf-8')



def optional_json(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def task_environment(iid, overrides):
    """Environment name for a task: its id prefix unless env/task-environments.json routes it elsewhere."""
    name=overrides.get(iid,iid.split('_')[0])
    if not name or name in ('.','..') or not all(c.isalnum() or c in '-_.' for c in name):
        raise ValueError(f'Unsafe environment name for {iid}: {name!r}')
    return name


def staged_metadata_environment(data, work, uv, base_python, base_sites, parent_site, parent_binding, task, files, shim=True):
    """Per-task env whose only addition is staged .dist-info metadata from task-metadata.json (no build step)."""
    iid=task['instance_id']
    target=work/'envs'/iid;interpreter=target/'bin/python';target_site=target/'lib/python3.12/site-packages'
    digest=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    binding={'base_commit':task['base_commit'],'metadata_sha256':digest,'parent':parent_binding}
    stamp=target/'heldout-ready.json'
    if stamp.exists():
        if json.loads(stamp.read_text())!=binding:raise RuntimeError(f'Metadata binding changed: {iid}')
        return interpreter
    if target.exists():raise RuntimeError(f'Incomplete metadata environment preserved: {target}')
    decoded={}
    for name,entry in files.items():
        parts=name.split('/')
        if len(parts)<2 or not parts[0].endswith('.dist-info') or any(p in ('','.','..') for p in parts) or chr(92) in name:
            raise ValueError(f'Staged metadata is not confined to a .dist-info directory: {iid}: {name}')
        blob=base64.b64decode(entry['base64'],validate=True)
        if hashlib.sha256(blob).hexdigest()!=entry['sha256']:raise ValueError(f'Staged metadata changed: {iid}: {name}')
        decoded[name]=blob
    run([uv,'venv','--python',base_python,target])
    (target_site/'_heldout_harness.pth').write_text('\n'.join([str(parent_site),*base_sites])+'\n')
    if shim:install_shim(data,target_site)
    for name,blob in decoded.items():
        output=target_site.joinpath(*name.split('/'));output.parent.mkdir(parents=True,exist_ok=True)
        output.write_bytes(blob)
    stamp.write_text(json.dumps(binding,indent=2)+'\n')
    return interpreter


def prepare_environments(data, config, work, base_python):
    """Install pinned repo overrides, inheriting the live scorer's harness wheels."""
    data,work,base_python=Path(data),Path(work),Path(base_python)
    uv=config.get('uv') or shutil.which('uv') or str(Path.home()/'.local/bin/uv')
    tasks={r['instance_id']:r for r in map(json.loads,(data/'tasks.jsonl').read_text().splitlines())}
    if not set(config['tasks'])<=tasks.keys():raise ValueError('Unknown held-out task IDs')
    work.mkdir(parents=True,exist_ok=True)
    base_sites=site_packages(base_python)
    routes={}
    # Optional training-pool extensions; absent files keep the held-out behavior byte for byte.
    overrides=optional_json(data/'env'/'task-environments.json')
    staged=optional_json(data/'task-metadata.json')
    env_of={iid:task_environment(iid,overrides) for iid in config['tasks']}
    for prefix in sorted(set(env_of.values())):
        env=work/'envs'/prefix;python=env/'bin/python';site=env/'lib/python3.12/site-packages'
        lock=data/'env'/prefix/'requirements.lock'
        # The original lock references a workstation wheel URL. In Colab, inherit
        # that package from /content/py312's live scoring wheelhouse instead.
        lines=[]
        for line in lock.read_text().splitlines():
            if line.startswith('swegemma @ '):continue
            lines.append(line)
        binding={'requirements_sha256':hashlib.sha256(lock.read_bytes()).hexdigest(),
                 'base_python':str(base_python),'base_sites':base_sites,
                 'shim_sha256':hashlib.sha256((data/'workspace_sitecustomize.py').read_bytes()).hexdigest() if prefix!='pydicom' else None,
                 'shim_loader':SHIM_LOADER if prefix!='pydicom' else None}
        marker=env/'heldout-ready.json'
        if marker.exists():
            if json.loads(marker.read_text())!=binding:raise RuntimeError(f'Environment binding changed: {env}')
        else:
            if env.exists():raise RuntimeError(f'Incomplete environment preserved: {env}')
            run([uv,'venv','--python',base_python,env])
            (site/'_heldout_harness.pth').write_text('\n'.join(base_sites)+'\n')
            if prefix!='pydicom':install_shim(data,site)
            portable=env/'requirements.lock';portable.write_text('\n'.join(lines)+'\n')
            with (env/'install.log').open('w') as log:run([uv,'pip','sync','--python',python,portable],log)
            marker.write_text(json.dumps(binding,indent=2)+'\n')
        for iid in [i for i in config['tasks'] if env_of[i]==prefix]:
            interpreter=python
            if iid in staged:
                interpreter=staged_metadata_environment(data,work,uv,base_python,base_sites,site,binding,
                                                        tasks[iid],staged[iid],shim=prefix!='pydicom')
            elif prefix=='sqlfluff':
                target=work/'envs'/iid;interpreter=target/'bin/python';target_site=target/'lib/python3.12/site-packages'
                stamp=target/'heldout-ready.json'
                metadata_binding={'base_commit':tasks[iid]['base_commit'],'parent':binding}
                if stamp.exists():
                    if json.loads(stamp.read_text())!=metadata_binding:raise RuntimeError(f'Metadata binding changed: {iid}')
                else:
                    if target.exists():raise RuntimeError(f'Incomplete metadata environment preserved: {target}')
                    run([uv,'venv','--python',base_python,target])
                    (target_site/'_heldout_harness.pth').write_text('\n'.join([str(site),*base_sites])+'\n')
                    install_shim(data,target_site)
                    with tempfile.TemporaryDirectory(prefix='metadata-',dir=work) as tmp:
                        with tarfile.open(data/'snapshots'/f'{iid}.tgz') as tar:tar.extractall(tmp,filter='data')
                        with (target/'metadata-build.log').open('w') as log:
                            run([interpreter,'setup.py','egg_info','--egg-base',target_site],log,cwd=tmp)
                    stamp.write_text(json.dumps(metadata_binding,indent=2)+'\n')
            routes[iid]={'repo':tasks[iid]['repo'],'python':str(interpreter),'environment':interpreter.parent.parent.name}
    (work/'routes.json').write_text(json.dumps(routes,indent=2)+'\n')
    return routes


def interpreter_groups(task_ids,routes):
    groups={}
    for iid in task_ids:
        route=routes[iid]
        group=groups.setdefault(route['environment'],{'python':route['python'],'repo':route['repo'],'tasks':[]})
        if group['python']!=route['python']:raise ValueError('Conflicting group interpreter')
        group['tasks'].append(iid)
    return groups


def execute_groups(config,bench,data,out,routes,server=None):
    """Run the same bench entry under each host interpreter; merge readable rows."""
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    summary={'config':config,'started':time.time(),'runs':[],'groups':{},'task_source':config.get('task_source','competition')}
    lock=threading.Lock()
    def one(name,group):
        if time.time()>config.get('_bench_deadline',float('inf')):
            with lock:
                summary['runs'].extend({'bundle':bundle,'task':iid,'skipped':'bench time cap'}
                                       for iid in group['tasks'] for bundle in config['bundles'])
            return
        directory=out/'groups'/name;directory.mkdir(parents=True,exist_ok=False)
        child={**config,'tasks':group['tasks'],'heldout_dir':str(data),'_heldout_worker':True}
        if server:child['_external_server']=server
        cfg_path=directory/'bench_config.json';cfg_path.write_text(json.dumps(child,indent=2))
        env={**os.environ,'GEMMA_BENCH_DIR':str(bench),'GEMMA_BENCH_CONFIG':str(cfg_path),
             'GEMMA_BENCH_OUT':str(directory),'GEMMA_BENCH_AGENTS':str(directory/'agents'),
             'GEMMA_BENCH_INPUT_ROOT':os.environ.get('GEMMA_BENCH_INPUT_ROOT','/kaggle/input')}
        code=Path(os.environ.get('GEMMA_BENCH_CODE_DIR',str(bench)))
        cmd=[group['python'],str(code/'bench_main_gemma.py')]
        if config.get('patch_validation'):
            env.update(CUDA_VISIBLE_DEVICES='',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
            # Colab containers may refuse user namespaces; the launch probes and records the choice.
            if config.get('patch_network_isolation',True):cmd=['unshare','-Urn',*cmd]
        with (directory/'console.log').open('w') as log:
            result=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT)
        path=directory/'summary.json'
        part=json.loads(path.read_text()) if path.exists() else {'runs':[]}
        observed={(r['task'],r['bundle']) for r in part['runs']}
        expected=[(iid,bundle) for iid in group['tasks'] for bundle in config['bundles']]
        for iid,bundle in expected:
            if (iid,bundle) not in observed:
                part['runs'].append({'task':iid,'bundle':bundle,'resolved':False,
                                    'exception':f'Group process produced no result (exit {result.returncode})'})
        with lock:
            summary['groups'][name]={'repo':group['repo'],'python':group['python'],'returncode':result.returncode,
                                     'summary':str(path),'tasks':group['tasks']}
            summary['runs'].extend(part['runs'])
            if result.returncode:summary.setdefault('errors',[]).append(f'{name}: child exit {result.returncode}')
            (out/'summary.json').write_text(json.dumps(summary,indent=2,default=str)+'\n')
    groups=interpreter_groups(config['tasks'],routes)
    # Optional "group_parallel" (training pool, 2026-10-16): per-task metadata environments make one group per
    # task, so several child processes share the external server. The default 1 keeps the sequential order.
    width=int(config.get('group_parallel',1))
    if width<=1:
        for name,group in groups.items():one(name,group)
    else:
        with ThreadPoolExecutor(max_workers=width) as pool:
            for future in [pool.submit(one,name,group) for name,group in groups.items()]:future.result()
    summary['finished']=time.time()
    (out/'summary.json').write_text(json.dumps(summary,indent=2,default=str)+'\n')
    return summary


def patch_worker(config,data,out):
    """The bench's CPU-only supplied-patch path: real verifier, no model imports."""
    import asyncio
    import importlib.metadata as md
    import xml.etree.ElementTree as ET
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.models import load_tasks
    from swegemma.harness.verification import verify_task
    from swegemma.sandbox.subprocess import SubprocessManager
    tasks={t.instance_id:t for t in load_tasks(data/'tasks.jsonl')}
    out.mkdir(parents=True,exist_ok=True)
    summary={'config':config,'runs':[],'cpu_only':True,'python':sys.executable,
             'packages':{k:md.version(k) for k in ['swegemma','adk-submission','google-adk','litellm']}}
    for iid in config['tasks']:
        for arm in ['gold','empty']:
            destination=out/iid/arm;destination.mkdir(parents=True,exist_ok=False)
            manager=SubprocessManager(base_dir=Path(config.get('sandbox_root','/content/heldout-sandboxes')),timeout_seconds=280)
            original=manager.exec;observations=[]
            def observed(sid,command,*,timeout=None):
                r=original(sid,command,timeout=timeout)
                if ' -m pytest ' in command:
                    for xml in manager._sandboxes[sid]['tmp'].glob('_swegemma_junit_*.xml'):
                        text=xml.read_text();(destination/'junit.xml').write_text(text)
                        cases=ET.fromstring(text).findall('.//testcase')
                        observations.append({'tests':len(cases),'failures':sum(c.find('failure') is not None for c in cases),
                                             'errors':sum(c.find('error') is not None for c in cases),'command':command})
                return r
            manager.exec=observed
            start=time.perf_counter()
            cfg=EvalConfig(tasks_path=data/'tasks.jsonl',snapshots_dir=data/'snapshots',results_dir=destination,
                           submission_dir=destination,models=ModelRegistry(),sandbox='subprocess',timeout_seconds=280,wheels_dir=None)
            result=asyncio.run(verify_task(manager,cfg,tasks[iid],data/'snapshots'/f'{iid}.tgz',
                              agent_patch=tasks[iid].patch if arm=='gold' else '',start_time=start))
            row=result.model_dump();row.pop('agent_patch',None)
            row.update(task=iid,bundle=arm,wall_seconds=time.perf_counter()-start,observations=observations,host_python=sys.executable)
            (destination/'result.json').write_text(json.dumps(row,indent=2,default=str)+'\n')
            summary['runs'].append(row)
            (out/'summary.json').write_text(json.dumps(summary,indent=2,default=str)+'\n')
    return summary


def external_registry(spec,aliases,adapter_names):
    from adk_submission import ModelRegistry
    from adk_submission.resolvers.generation import install_litellm_reasoning_patch
    from google.adk.models.lite_llm import LiteLlm
    install_litellm_reasoning_patch()
    registry=ModelRegistry()
    names={alias:spec['model'] for alias in aliases}
    for name in adapter_names:names.update({name:name,'adapter:'+name:name})
    for alias,name in names.items():
        registry.register(alias,LiteLlm(model='openai/'+name,api_base=spec['base_url'],api_key='EMPTY'))
    return registry
