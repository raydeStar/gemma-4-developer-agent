"""Synthetic CPU checks for held-out dispatch and preservation of the legacy bench."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'dev/kaggle-bench/dataset'))
import bench_heldout


class BenchTests(unittest.TestCase):
    def test_competition_source_default(self):
        root=Path('/content/kaggle_input')
        expected=root/'competitions/gemma-4-developer-agent'
        self.assertEqual(bench_heldout.data_directory({},root),expected)
        self.assertEqual(bench_heldout.data_directory({'task_source':'competition'},root),expected)
        with self.assertRaises(ValueError):bench_heldout.data_directory({'task_source':'typo'},root)

    def test_per_repository_and_sqlfluff_metadata_routes(self):
        routes={iid:{'repo':repo,'python':f'/content/envs/{env}/bin/python','environment':env}
                for iid,repo,env in [('pydicom_1','pydicom/pydicom','pydicom'),('pydicom_2','pydicom/pydicom','pydicom'),
                                    ('sqlfluff_3','sqlfluff/sqlfluff','sqlfluff_3'),('sqlfluff_4','sqlfluff/sqlfluff','sqlfluff_4')]}
        groups=bench_heldout.interpreter_groups(list(routes),routes)
        self.assertEqual(groups['pydicom']['tasks'],['pydicom_1','pydicom_2'])
        self.assertEqual(len(groups),3)

    def _pool_fixture(self, tmp, staged=True):
        import base64,hashlib,json
        data=tmp/'data';(data/'env/mpmath').mkdir(parents=True);(data/'env/mpmath-r2').mkdir();(data/'env/flask').mkdir()
        for name in ['mpmath','mpmath-r2','flask']:(data/'env'/name/'requirements.lock').write_text(f'{name}-dep==1\n')
        rows=[{'instance_id':iid,'repo':repo,'base_commit':'c'+iid} for iid,repo in
              [('mpmath_1','mpmath/mpmath'),('mpmath_2','mpmath/mpmath'),('flask_3','pallets/flask')]]
        (data/'tasks.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
        (data/'workspace_sitecustomize.py').write_text('SHIM=1\n')
        (data/'env/task-environments.json').write_text(json.dumps({'mpmath_2':'mpmath-r2'}))
        if staged:
            blob=b'Metadata-Version: 2.1\nName: mpmath\n'
            entry={'mpmath-1.0.dist-info/METADATA':{'sha256':hashlib.sha256(blob).hexdigest(),'base64':base64.b64encode(blob).decode()}}
            (data/'task-metadata.json').write_text(json.dumps({iid:entry for iid in ['mpmath_1','mpmath_2','flask_3']}))
        return data

    def _fake_tools(self):
        """Stand-ins for uv: create the venv layout and record every command."""
        from unittest import mock
        calls=[]
        def fake_run(command,log=None,**kwargs):
            command=list(map(str,command));calls.append(command)
            if command[1]=='venv':(Path(command[-1])/'lib/python3.12/site-packages').mkdir(parents=True)
        return calls,[mock.patch.object(bench_heldout,'run',fake_run),
                      mock.patch.object(bench_heldout,'site_packages',lambda python:['/base/site-packages'])]

    def test_pool_routes_overrides_and_staged_metadata(self):
        import json,tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);data=self._pool_fixture(tmp);work=tmp/'work'
            calls,patches=self._fake_tools()
            for p in patches:p.start()
            try:
                config={'tasks':['mpmath_1','mpmath_2','flask_3'],'uv':'uv'}
                routes=bench_heldout.prepare_environments(data,config,work,Path('/base/python'))
                self.assertEqual({k:v['environment'] for k,v in routes.items()},
                                 {'mpmath_1':'mpmath_1','mpmath_2':'mpmath_2','flask_3':'flask_3'})
                parents={iid:(work/'envs'/iid/'lib/python3.12/site-packages/_heldout_harness.pth').read_text().splitlines()[0]
                         for iid in routes}
                self.assertEqual(Path(parents['mpmath_1']).parts[-4],'mpmath')
                self.assertEqual(Path(parents['mpmath_2']).parts[-4],'mpmath-r2')  # routed to the second recipe
                self.assertEqual(Path(parents['flask_3']).parts[-4],'flask')
                meta=work/'envs/mpmath_2/lib/python3.12/site-packages/mpmath-1.0.dist-info/METADATA'
                self.assertEqual(meta.read_bytes(),b'Metadata-Version: 2.1\nName: mpmath\n')
                self.assertTrue((work/'envs/mpmath_2/lib/python3.12/site-packages/_heldout_src_shim.pth').exists())
                self.assertFalse(any('egg_info' in c for c in calls))  # staged metadata needs no build step
                synced=[c[-1] for c in calls if c[1:3]==['pip','sync']]
                self.assertEqual(len(synced),3)
                # A second preparation reuses the stamped environments and builds nothing.
                before=len(calls)
                self.assertEqual(bench_heldout.prepare_environments(data,config,work,Path('/base/python')),routes)
                self.assertEqual(len(calls),before)
                # Changed metadata is refused rather than silently reused.
                staged=json.loads((data/'task-metadata.json').read_text())
                staged['mpmath_1']['mpmath-1.0.dist-info/METADATA']['sha256']='0'*64
                (data/'task-metadata.json').write_text(json.dumps(staged))
                with self.assertRaisesRegex(RuntimeError,'Metadata binding changed'):
                    bench_heldout.prepare_environments(data,config,work,Path('/base/python'))
            finally:
                for p in patches:p.stop()

    def test_staged_metadata_is_confined_and_hash_checked(self):
        import base64,tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);data=self._pool_fixture(tmp)
            calls,patches=self._fake_tools()
            for p in patches:p.start()
            try:
                task={'instance_id':'flask_3','base_commit':'c'}
                good=base64.b64encode(b'x').decode()
                for i,(name,digest) in enumerate([('../evil.pth',None),('pkg/__init__.py',None),
                                                  ('x.dist-info/METADATA','0'*64)]):
                    import hashlib
                    files={name:{'sha256':digest or hashlib.sha256(b'x').hexdigest(),'base64':good}}
                    with self.assertRaises(ValueError):
                        bench_heldout.staged_metadata_environment(data,tmp/f'w{i}','uv',Path('/p'),[],Path('/s'),{},task,files)
                    self.assertFalse((tmp/f'w{i}/envs/flask_3').exists())  # refused before any venv exists
            finally:
                for p in patches:p.stop()

    def test_heldout_layout_without_pool_files_is_unchanged(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);data=self._pool_fixture(tmp,staged=False)
            (data/'env/task-environments.json').unlink()
            calls,patches=self._fake_tools()
            for p in patches:p.start()
            try:
                routes=bench_heldout.prepare_environments(data,{'tasks':['mpmath_1','mpmath_2','flask_3'],'uv':'uv'},
                                                          tmp/'work',Path('/base/python'))
            finally:
                for p in patches:p.stop()
            self.assertEqual({k:v['environment'] for k,v in routes.items()},
                             {'mpmath_1':'mpmath','mpmath_2':'mpmath','flask_3':'flask'})
            self.assertEqual(sum(c[1]=='venv' for c in calls),2)
        with self.assertRaises(ValueError):bench_heldout.task_environment('a_1',{'a_1':'../x'})

    def test_group_parallel_overlaps_children_and_merges_every_row(self):
        import json,tempfile,threading,time
        from unittest import mock
        state={'active':0,'peak':0};lock=threading.Lock()
        def fake_child(cmd,env=None,stdout=None,stderr=None):
            with lock:state['active']+=1;state['peak']=max(state['peak'],state['active'])
            time.sleep(0.2)
            cfg=json.loads(Path(env['GEMMA_BENCH_CONFIG']).read_text())
            rows=[{'task':t,'bundle':b,'resolved':True} for t in cfg['tasks'] for b in cfg['bundles']]
            Path(env['GEMMA_BENCH_OUT'],'summary.json').write_text(json.dumps({'runs':rows}))
            with lock:state['active']-=1
            return mock.Mock(returncode=0)
        routes={f't_{i}':{'repo':'r','python':f'/envs/t_{i}/bin/python','environment':f't_{i}'} for i in range(6)}
        for width,peak in [(1,1),(3,3)]:
            state.update(active=0,peak=0)
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(bench_heldout.subprocess,'run',fake_child):
                config={'tasks':list(routes),'bundles':['a','b'],'group_parallel':width}
                summary=bench_heldout.execute_groups(config,Path(tmp),Path(tmp),Path(tmp)/'out',routes)
            self.assertEqual(state['peak'],peak)
            self.assertEqual(len(summary['runs']),12)
            self.assertEqual(set(summary['groups']),set(routes))
            self.assertNotIn('errors',summary)

    def test_legacy_evaluation_functions_unchanged(self):
        before=ast.parse((ROOT/'eval/heldout-colab-20261011/bench_main_gemma.before.py').read_text())
        after=ast.parse((ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text())
        old={n.name:ast.dump(n) for n in before.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        new={n.name:ast.dump(n) for n in after.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        for name in ['metrics','evaluate_one','record','_evaluate_async','_run_parallel','run_sync']:
            self.assertEqual(old[name],new[name],name)

    def test_patch_only_dispatch_precedes_model_import(self):
        source=(ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text()
        self.assertLess(source.index('bench_heldout.patch_worker'),source.index('import torch'))
        self.assertLess(source.index('bench_heldout.patch_worker'),source.index('nvidia-smi'))

    def test_server_configuration_unchanged(self):
        before=ast.parse((ROOT/'eval/heldout-colab-20261011/bench_main_gemma.before.py').read_text())
        after=ast.parse((ROOT/'dev/kaggle-bench/dataset/bench_main_gemma.py').read_text())
        start=next(i for i,n in enumerate(before.body) if isinstance(n,ast.Assign) and
                   any(isinstance(t,ast.Name) and t.id=='t0' for t in n.targets))
        end=next(i for i,n in enumerate(before.body) if isinstance(n,ast.FunctionDef) and n.name=='metrics')
        current=next(n for n in after.body if isinstance(n,ast.If) and "'_external_server'" in ast.unparse(n.test))
        self.assertEqual([ast.dump(n) for n in before.body[start:end]], [ast.dump(n) for n in current.orelse])

    def test_src_shim_survives_shadowing_sitecustomize(self):
        # Ubuntu's python3.12 has a stdlib sitecustomize.py ahead of site-packages. A PYTHONPATH
        # directory with its own sitecustomize.py reproduces that precedence in a real venv.
        import json,os,subprocess,tempfile,venv
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);data=tmp/'data';data.mkdir()
            (data/'workspace_sitecustomize.py').write_bytes((ROOT/'eval/heldout/workspace_sitecustomize.py').read_bytes())
            venv.create(tmp/'env',with_pip=False)
            python=next(p for p in [tmp/'env/bin/python',tmp/'env/Scripts/python.exe'] if p.exists())
            site=Path(subprocess.check_output([str(python),'-c','import sysconfig;print(sysconfig.get_paths()["purelib"])'],text=True).strip())
            bench_heldout.install_shim(data,site)
            workspace=tmp/'workspace';(workspace/'src/srcpkg').mkdir(parents=True)
            (workspace/'src/srcpkg/__init__.py').write_text('VALUE=1\n')
            shadow=tmp/'shadow';shadow.mkdir();(shadow/'sitecustomize.py').write_text('SHADOW=True\n')
            probe='import json,sitecustomize,srcpkg;print(json.dumps([getattr(sitecustomize,"SHADOW",False),srcpkg.VALUE]))'
            env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}
            env['PYTHONPATH']=os.pathsep.join([str(workspace),str(shadow)])
            out=subprocess.run([str(python),'-c',probe],env=env,capture_output=True,text=True,cwd=tmp)
            self.assertEqual(out.returncode,0,out.stderr)
            self.assertEqual(json.loads(out.stdout),[True,1])  # shadowed, yet src/ is importable

            # SubprocessManager.start() creates a nested sandbox venv from the host venv interpreter
            # and links host site-packages via directory lines in _host_env.pth, then runs python -s
            # with PYTHONSAFEPATH=1 and PYTHONNOUSERSITE=1. Verify the child venv still loads src/.
            sandbox_venv=tmp/'sandbox_venv'
            mk_child=(
                'import pathlib, sys, venv; '
                f'd = pathlib.Path({str(sandbox_venv)!r}); '
                'venv.create(d, system_site_packages=False, with_pip=False); '
                'sp = next(d.glob("**/site-packages")); '
                f'(sp / "_host_env.pth").write_text({str(site)!r} + "\\n")'
            )
            subprocess.run([str(python),'-c',mk_child],env=env,check=True,cwd=tmp)
            child_py=next(p for p in [sandbox_venv/'bin/python',sandbox_venv/'Scripts/python.exe'] if p.exists())
            child_env={**env,'PYTHONSAFEPATH':'1','PYTHONNOUSERSITE':'1'}
            child_out=subprocess.run([str(child_py),'-s','-c',probe],env=child_env,capture_output=True,text=True,cwd=tmp)
            self.assertEqual(child_out.returncode,0,child_out.stderr)
            self.assertEqual(json.loads(child_out.stdout),[True,1])

            # Even if heldout.tar has the legacy 23-line workspace_sitecustomize.py without the hook,
            # install_shim appends _CHILD_VENV_HOOK so child sandbox venvs still load src/.
            legacy_lines=(ROOT/'eval/heldout/workspace_sitecustomize.py').read_text().splitlines()[:22]
            (data/'workspace_sitecustomize.py').write_text('\n'.join(legacy_lines)+'\n')
            bench_heldout.install_shim(data,site)
            sandbox_venv2=tmp/'sandbox_venv2'
            mk_child2=mk_child.replace(repr(str(sandbox_venv)),repr(str(sandbox_venv2)))
            subprocess.run([str(python),'-c',mk_child2],env=env,check=True,cwd=tmp)
            child_py2=next(p for p in [sandbox_venv2/'bin/python',sandbox_venv2/'Scripts/python.exe'] if p.exists())
            child_out2=subprocess.run([str(child_py2),'-s','-c',probe],env=child_env,capture_output=True,text=True,cwd=tmp)
            self.assertEqual(child_out2.returncode,0,child_out2.stderr)
            self.assertEqual(json.loads(child_out2.stdout),[True,1])

            (site/'_heldout_src_shim.pth').unlink()  # the old sitecustomize-only install fails the same probe
            self.assertNotEqual(subprocess.run([str(python),'-c',probe],env=env,capture_output=True,cwd=tmp).returncode,0)

    def test_diffcheck_src_layout_and_underscore_test_files(self):
        import json,os,subprocess,tempfile
        script=ROOT/'submissions/v4-editguard/skills/verify-fix/scripts/diffcheck.py'
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);ws=tmp/'workspace';fake_pytest=tmp/'fake_pytest'
            (ws/'src/pkg').mkdir(parents=True);(ws/'test').mkdir();fake_pytest.mkdir()
            (ws/'src/pkg/__init__.py').write_text('')
            (ws/'src/pkg/mod.py').write_text('def add(a, b):\n    return a - b\n\ndef double(x):\n    return x * 2\n')
            (ws/'test/mod_test.py').write_text('from pkg.mod import double\n\ndef test_double():\n    assert double(3) == 6\n')
            # Minimal pytest -m shim so CPU environments without pytest installed still exercise regression_check
            (fake_pytest/'pytest.py').write_text(
                'import importlib.util, sys\n'
                'files = [a for a in sys.argv[1:] if a.endswith(".py")]\n'
                'passed = failed = 0\n'
                'for f in files:\n'
                '    spec = importlib.util.spec_from_file_location("m", f)\n'
                '    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n'
                '    for k, fn in list(vars(mod).items()):\n'
                '        if k.startswith("test_") and callable(fn):\n'
                '            try:\n'
                '                fn(); passed += 1\n'
                '            except Exception:\n'
                '                failed += 1; print(f"FAILED {f}::{k} - AssertionError")\n'
                'print(f"==== {failed} failed, {passed} passed in 0.01s ====" if failed else f"==== {passed} passed in 0.01s ====")\n'
                'sys.exit(1 if failed else 0)\n'
            )
            git=lambda *a:subprocess.run(['git','-C',str(ws),*a],check=True,capture_output=True)
            git('init','-q');git('-c','user.email=x@y','-c','user.name=x','add','-A');git('-c','user.email=x@y','-c','user.name=x','commit','-qm','orig')
            # Put ws/src on PYTHONPATH to simulate an editable install of the edited workspace
            env={**os.environ,'PYTHONPATH':os.pathsep.join([str(ws/'src'),str(ws),str(fake_pytest)]),'PWD':str(ws)}
            (ws/'src/pkg/mod.py').write_text('def add(a, b):\n    return a + b\n\ndef double(x):\n    return x * 2\n')
            (ws/'check_issue.py').write_text('from pkg.mod import add\nassert add(2, 3) == 5\n')
            r1=json.loads(subprocess.check_output([sys.executable,str(script)],cwd=ws,env=env,text=True))
            self.assertEqual(r1['verdict'],'PASS',r1)
            self.assertEqual(r1['existing_tests']['tests_run'],['test/mod_test.py'])

            # Break double() while keeping add() fixed -> must report REGRESSION on test/mod_test.py::test_double
            (ws/'src/pkg/mod.py').write_text('def add(a, b):\n    return a + b\n\ndef double(x):\n    return x * 3\n')
            (ws/'check_issue.py').write_text('from pkg.mod import add\nassert add(2, 3) == 5\n')
            r2=json.loads(subprocess.check_output([sys.executable,str(script)],cwd=ws,env=env,text=True))
            self.assertEqual(r2['verdict'],'REGRESSION',r2)
            self.assertEqual(r2['existing_tests']['newly_failing'],['test/mod_test.py::test_double'])


if __name__=='__main__':unittest.main()



