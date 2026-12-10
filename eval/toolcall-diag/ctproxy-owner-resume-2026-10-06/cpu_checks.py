def main():
    import ast,contextlib,datetime,hashlib,importlib.util,io,json,os,pathlib,subprocess,sys
    d=pathlib.Path(__file__).resolve().parent
    sys.dont_write_bytecode=True
    runner=d/'runner.py'; tree=ast.parse(runner.read_text())
    assert all(isinstance(n,(ast.Expr,ast.FunctionDef,ast.If)) for n in tree.body)
    assert len([n for n in tree.body if isinstance(n,ast.If)])==1
    before=sorted(str(p) for p in d.rglob('*'))
    output=io.StringIO()
    spec=importlib.util.spec_from_file_location('ctproxy_import_check',runner)
    module=importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output): spec.loader.exec_module(module)
    assert output.getvalue()==''
    assert before==sorted(str(p) for p in d.rglob('*'))
    assert 'vllm' not in sys.modules and 'torch' not in sys.modules
    env=os.environ.copy();env.update(PYTHONDONTWRITEBYTECODE='1',CUDA_VISIBLE_DEVICES='')
    result=subprocess.run([sys.executable,str(runner),'--synthetic-stub'],capture_output=True,text=True,env=env,timeout=45)
    assert result.returncode==0,(result.stdout,result.stderr)
    stub=json.loads(result.stdout)
    assert stub['status']=='CPU_SPAWN_STUB_PASS' and stub['child']['module_name']=='__mp_main__'
    receipt={'status':'CPU_IMPORT_AND_SPAWN_PASS','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'runner_sha256':hashlib.sha256(runner.read_bytes()).hexdigest(),'import_stdout_stderr_empty':True,'import_file_tree_unchanged':True,'GPU_frameworks_not_imported':True,'stub':stub,'parent_test_pid':os.getpid()}
    (d/'CPU-checks-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))

if __name__=='__main__': main()
