import datetime,hashlib,json,os,pathlib,subprocess,time,zipfile,textwrap

def main():
    D=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-owner-resume-2026-10-06')
    W=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-2026-10-06/wheelhouse-v25')
    BASE=pathlib.Path('/home/raydestar/gemma4-recon/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12')
    SITE='/home/raydestar/gemma4-recon/.venv-inference-local-compat/lib/python3.12/site-packages'
    ENV=pathlib.Path('/tmp/ctproxy-owner-resume-2026-10-06/env')
    DEADLINE=datetime.datetime.fromisoformat('2026-10-06T22:27:00+00:00')
    receipt={'label':'CT-PROXY DECLARED_LOCAL_BASE','base_reused_read_only':SITE,'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'commands':[],'GPU_model_loads':0}
    def save():(D/'Linux-setup-receipt.json').write_text(json.dumps(receipt,indent=2))
    def run(name,args,limit=300):
     remaining=(DEADLINE-datetime.datetime.now(datetime.timezone.utc)).total_seconds()
     if remaining<=0:raise SystemExit('Original evaluation stop reached')
     env=os.environ.copy();env.update({'PYTHONDONTWRITEBYTECODE':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1','PIP_NO_INDEX':'1','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'})
     t=time.monotonic()
     with (D/(name+'.log')).open('w') as f:r=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,env=env,timeout=min(remaining,limit))
     x={'name':name,'exit_code':r.returncode,'seconds':time.monotonic()-t};receipt['commands'].append(x);save();print(json.dumps(x),flush=True)
     return r.returncode
    assert not ENV.exists();ENV.parent.mkdir(parents=True,exist_ok=True);save()
    assert run('new-linux-env',[str(BASE),'-m','venv',str(ENV)])==0
    site=ENV/'lib/python3.12/site-packages'
    (site/'zz_ctproxy_authorized_base.pth').write_text(SITE+'\n')
    python=str(ENV/'bin/python');wheels=sorted(str(p) for p in W.glob('*.whl'));assert len(wheels)==41
    # Local wheel URLs, exact verified starter no-deps procedure; inherited package
    # paths occur after the new environment's own site-packages.
    assert run('V25-overlay-install',[python,'-m','pip','install','-q','--no-deps','--force-reinstall',*wheels],600)==0
    run('overlay-pip-check',[python,'-m','pip','check'])
    check='''
    import hashlib,importlib.metadata,json,pathlib,sys,zipfile
    import vllm,transformers,compressed_tensors,xgrammar,torch
    from vllm.tool_parsers.gemma4_tool_parser import Gemma4ToolParser
    from vllm.reasoning.gemma4_reasoning_parser import Gemma4ReasoningParser
    root=pathlib.Path(sys.prefix)/'lib/python3.12/site-packages'
    expected={'vllm':'0.19.1','transformers':'5.13.1','compressed-tensors':'0.15.0.1','xgrammar':'0.2.5.post1'}
    rows=[]
    for name,version in expected.items():
     dist=importlib.metadata.distribution(name);assert dist.version==version,(name,dist.version)
     assert str(dist._path).startswith(str(root)),(name,str(dist._path))
     rows.append({'name':name,'version':dist.version,'dist_info':str(dist._path)})
    for module in [vllm,transformers,compressed_tensors,xgrammar]:assert str(pathlib.Path(module.__file__).resolve()).startswith(str(root)),module.__file__
    parser=pathlib.Path(vllm.__file__).parent/'tool_parsers/gemma4_tool_parser.py'
    receipt={'label':'CT-PROXY DECLARED_LOCAL_BASE','imports':'PASS','xgrammar_resolves_V25':True,'pinned_packages':rows,'parser_file':str(parser),'parser_sha256':hashlib.sha256(parser.read_bytes()).hexdigest(),'torch_distribution':importlib.metadata.version('torch'),'torch_build':torch.__version__,'torch_cuda':torch.version.cuda,'GPU_model_loads':0,'Kaggle_base_parity':'UNKNOWN'}
    pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-owner-resume-2026-10-06/import-admission.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))'''
    check=textwrap.dedent(check)
    code=run('required-overlay-imports',[python,'-c',check],180)
    receipt['status']='IMPORTS_PASS' if code==0 else 'IMPORTS_BLOCKED_NO_RETRY';save()

if __name__ == '__main__':
    main()

