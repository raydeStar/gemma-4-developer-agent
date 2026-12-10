from pathlib import Path
import hashlib,json,os,subprocess,time,sys,tempfile
root=Path.cwd(); out=root/'artifacts/workflow-integration-v2'; tool=Path(r'C:\Users\Ayric\Source\Repos\agent-workflow-tools')
records=[]
def call(name,args,env,expected):
 start=time.perf_counter(); p=subprocess.run(args,cwd=root,env=env,capture_output=True,text=True,timeout=450)
 (out/(name+'.stdout.txt')).write_text(p.stdout); (out/(name+'.stderr.txt')).write_text(p.stderr)
 records.append({'id':name,'argv':args,'exit_code':p.returncode,'expected_exit':expected,'seconds':time.perf_counter()-start})
 (out/'commands.json').write_text(json.dumps(records,indent=2))
 assert p.returncode==expected,(name,p.returncode,p.stderr)
 return p
base=['powershell.exe','-NoProfile','-File','dev/workflow.ps1']
env=dict(os.environ);env.pop('AGENT_WORKFLOW_TOOLS',None)
call('unset-dependency',base+['verify','--all'],env,2)
env['AGENT_WORKFLOW_TOOLS']=str(out/'absent')
call('missing-dependency',base+['verify','--all'],env,2)
stub=out/'stub';stub.mkdir(); (stub/'workflow.py').write_text('import sys\nprint("synthetic forwarded failure")\nsys.exit(7)\n')
env['AGENT_WORKFLOW_TOOLS']=str(stub)
call('native-exit',base+['verify','--all'],env,7)
env['AGENT_WORKFLOW_TOOLS']=str(tool)
call('old-handoff-stale',base+['resume','--file','artifacts/workflow-handoff-2026-10-03.json'],env,3)
call('checks',base+['verify','--all','--run','--output','artifacts/workflow-integration-v2/checks.json'],env,0)
# Use the project's public synthetic fixture and its actual unchanged gate.
sys.path.insert(0,str(root/'official/probes'))
from test_promotion_gate import Fixture
start=time.perf_counter()
with tempfile.TemporaryDirectory(prefix='awt-empty-gate-') as directory:
 fixture=Fixture(Path(directory)); fixture.evidence['runs']=[]
 result=fixture.assess()
 assert result['decision']=='BLOCKED',result
 (out/'empty-evidence-gate.json').write_text(json.dumps(result,indent=2))
records.append({'id':'empty-evidence-gate','interface':'test_promotion_gate.Fixture.assess -> promotion_gate.evaluate','seconds':time.perf_counter()-start,'actual_decision':result['decision'],'real_run_evidence':0})
(out/'commands.json').write_text(json.dumps(records,indent=2))
print(json.dumps(records,indent=2))
