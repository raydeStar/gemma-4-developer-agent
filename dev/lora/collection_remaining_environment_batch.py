"""One bounded sequential CPU batch for untouched members of the frozen roster."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
OUT=ROSTER/'remaining-environment-batch-20261012'
RUNNER=Path(__file__).with_name('collection_environment_control_v2.py')
OWNER='gemma-recovery-control-v2-20261012'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path,value):
    with path.open('x') as stream:json.dump(value,stream,indent=2);stream.write('\n')


def selection(roster,images,audit,attempted):
    rows=[]
    for task in roster['selected']:
        iid=task['instance_id'];reasons=[]
        if iid in attempted:reasons.append('PRIOR_ATTEMPT_RETAINED_NO_RETRY')
        if images[iid]['state']!='MANIFEST_RESOLVED':reasons.append('IMAGE_UNAVAILABLE')
        if any(p['git_parse_state'] not in ('PARSES','EMPTY_PATCH') for p in audit[iid]['patches']):
            reasons.append('OPAQUE_PATCH_SYNTAX_REJECTED')
        rows.append({'instance_id':iid,'repository':task['repository'],'eligible_for_this_cpu_batch':not reasons,
                     'reasons':reasons,'compressed_layer_bytes':images[iid].get('compressed_layer_bytes',0)})
    return rows


def prepare():
    roster_path=ROSTER/'roster.json';audit_path=ROSTER/'patch-framing-audit-20261012-r2/result.json'
    roster=json.loads(roster_path.read_text());audit_source=json.loads(audit_path.read_text())
    if audit_source['git_tool_errors']:raise ValueError('Patch audit contains unresolved tool errors')
    images={r['instance_id']:r for r in json.loads((ROSTER/'image-identities/result.json').read_text())['rows']}
    audit={r['instance_id']:r for r in audit_source['rows']};attempted={}
    for marker in ROSTER.glob('**/execution-start.json'):
        path=marker.parent/'plan.json';plan=json.loads(path.read_text())
        if plan.get('instance_id'):attempted[plan['instance_id']]=str(path.relative_to(ROOT))
    rows=selection(roster,images,audit,attempted)
    scheduled=[r['instance_id'] for r in rows if r['eligible_for_this_cpu_batch']]
    if len(scheduled)!=9:raise ValueError('Expected nine untouched available/parseable tasks; inspect changed state')
    OUT.mkdir(exist_ok=False)
    bindings=[Path(__file__),RUNNER,Path(__file__).with_name('collection_image_identity.py'),roster_path,audit_path,
              ROSTER/'image-identities/result.json']
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'FROZEN_REMAINING_CPU_ENVIRONMENT_BATCH',
          'all_roster_rows':rows,'scheduled':scheduled,'prior_attempts':attempted,
          'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in bindings},
          'automatic_retries':0,'replacements':0,'max_concurrency':1,'gpu_devices':0,'model_calls':0,'paid_calls':0,
          'max_batch_wall_seconds':5400,'max_task_worker_wall_seconds':1200,
          'task_limits':{'cpu_cores':1,'memory_bytes':4294967296,'verification_seconds':300,
                         'network':'none','max_containers_per_task':2},
          'limits_scope':'CPU/memory/network limits apply to task containers. Docker image downloads/extraction use daemon resources.',
          'stop_policy':'Continue distinct scheduled tasks after completed negative/infrastructure outcomes. Stop the batch on worker timeout, missing terminal receipt, remaining owned container, changed binding or total deadline; retain unstarted slots.',
          'owner_gpu_hold':'Active; no GPU request or restart.'}
    write_new(OUT/'plan.json',plan)
    prepared=[]
    for iid in scheduled:
        with (OUT/(iid+'.prepare.log')).open('xb') as log:
            result=subprocess.run([sys.executable,'-u',str(RUNNER),'prepare',iid],stdout=log,stderr=subprocess.STDOUT,timeout=60)
        row={'instance_id':iid,'exit_code':result.returncode};prepared.append(row)
        if result.returncode:
            write_new(OUT/'preparation-failure.json',{'rows':prepared,'unprepared':scheduled[len(prepared):]})
            raise SystemExit('Batch preparation stopped; no task execution')
        path=ROSTER/'initial-controls-v2'/iid/'plan.json'
        row['plan_sha256']=sha(path)
    write_new(OUT/'prepared.json',{'rows':prepared,'plan_sha256':sha(OUT/'plan.json')})
    print(json.dumps({'state':'NINE_CPU_CONTROL_PLANS_FROZEN','tasks':scheduled,
                      'compressed_layer_bytes':sum(r['compressed_layer_bytes'] for r in rows if r['eligible_for_this_cpu_batch'])}),flush=True)


def execute():
    import docker
    plan=json.loads((OUT/'plan.json').read_text());prepared=json.loads((OUT/'prepared.json').read_text())
    if prepared['plan_sha256']!=sha(OUT/'plan.json'):raise ValueError('Batch plan changed')
    for name,expected in plan['source_hashes'].items():
        if sha(ROOT/name)!=expected:raise ValueError('Batch source binding changed')
    for row in prepared['rows']:
        if sha(ROSTER/'initial-controls-v2'/row['instance_id']/'plan.json')!=row['plan_sha256']:
            raise ValueError('Per-task plan changed')
    write_new(OUT/'execution-start.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'pid':os.getpid(),
                                         'plan_sha256':sha(OUT/'plan.json')})
    started=time.monotonic();rows=[];client=docker.from_env(timeout=60);stop=None
    try:
        for iid in plan['scheduled']:
            remaining=plan['max_batch_wall_seconds']-(time.monotonic()-started)
            if remaining<=0:stop='BATCH_DEADLINE';break
            if client.containers.list(all=True,filters={'label':'gemma.recovery.owner='+OWNER}):
                stop='OWNED_CONTAINER_PRESENT';break
            print(json.dumps({'phase':'starting_cpu_control','instance_id':iid,'completed':len(rows),'scheduled':len(plan['scheduled'])}),flush=True)
            task_out=ROSTER/'initial-controls-v2'/iid
            row={'instance_id':iid};rows.append(row)
            try:
                with (OUT/(iid+'.execute.log')).open('xb') as log:
                    result=subprocess.run([sys.executable,'-u',str(RUNNER),'execute',iid],stdout=log,
                        stderr=subprocess.STDOUT,timeout=min(remaining,plan['max_task_worker_wall_seconds']))
                row['worker_exit_code']=result.returncode
            except subprocess.TimeoutExpired:
                row['state']='WORKER_TIMEOUT';stop='WORKER_TIMEOUT'
                # Only this newly launched task's containers belong on the cleanup tray.
                owned=client.containers.list(all=True,filters={'label':['gemma.recovery.owner='+OWNER,'gemma.recovery.task='+iid]})
                row['timeout_cleanup_container_ids']=[]
                for container in owned:
                    container.reload()
                    if container.labels.get('gemma.recovery.owner')!=OWNER or container.labels.get('gemma.recovery.task')!=iid:
                        raise ValueError('Cleanup ownership mismatch')
                    container.remove(force=True,v=True);row['timeout_cleanup_container_ids'].append(container.id)
            terminal=next((task_out/name for name in ('result.json','failure.json') if (task_out/name).exists()),None)
            if terminal:
                receipt=json.loads(terminal.read_text());row['terminal_receipt']=str(terminal.relative_to(ROOT));row['terminal_sha256']=sha(terminal)
                row['state']=receipt['state'];row['controls_passed']=receipt.get('controls_passed',False)
            elif not stop:stop='MISSING_TERMINAL_RECEIPT';row['state']=stop
            if client.containers.list(all=True,filters={'label':'gemma.recovery.owner='+OWNER}):stop='OWNED_CONTAINER_REMAINS'
            write_new(OUT/(iid+'.receipt.json'),row)
            print(json.dumps({'phase':'cpu_control_finished',**row}),flush=True)
            if stop:break
        result={'state':'BATCH_STOPPED' if stop else 'BATCH_FINISHED','stop_reason':stop,'rows':rows,
                'at_utc':datetime.now(timezone.utc).isoformat(),'scheduled_tasks':len(plan['scheduled']),
                'started_tasks':len(rows),'unstarted':plan['scheduled'][len(rows):],
                'initial_controls_passed':sum(r.get('controls_passed',False) for r in rows),
                'seconds':time.monotonic()-started,'gpu_devices':0,'model_calls':0,'paid_calls':0,
                'remaining_owned_containers':[c.id for c in client.containers.list(all=True,filters={'label':'gemma.recovery.owner='+OWNER})],
                'campaign_launchable':False}
        write_new(OUT/'result.json',result)
        print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
    except Exception as exc:
        write_new(OUT/'batch-error.json',{'exception_type':type(exc).__name__,'rows':rows,'seconds':time.monotonic()-started})
        raise SystemExit('CPU batch stopped; error receipt preserved') from None
    finally:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','execute']);args=parser.parse_args()
    prepare() if args.action=='prepare' else execute()
