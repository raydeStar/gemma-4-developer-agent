"""Metadata-only snapshot of all sixteen prospective environment slots."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil

import docker

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    stamp=datetime.now(timezone.utc)
    roster=json.loads((ROSTER/'roster.json').read_text())
    audit_path=ROSTER/'patch-framing-audit-20261012-r2/result.json'
    audit={r['instance_id']:r for r in json.loads(audit_path.read_text())['rows']}
    batch=ROSTER/'remaining-environment-batch-20261012-r2'
    prepared={r['instance_id']:r for r in json.loads((batch/'prepared.json').read_text())['rows']}
    batch_start=json.loads((batch/'execution-start.json').read_text())
    try:os.kill(batch_start['pid'],0);live=True
    except ProcessLookupError:live=False
    rows=[];bindings={str(audit_path.relative_to(ROOT)):sha(audit_path)}
    for task in roster['selected']:
        iid=task['instance_id'];row={'instance_id':iid,'repository':task['repository']}
        image=json.loads((ROSTER/'image-identities'/f'{iid}.receipt.json').read_text())
        row['image_resolved']=image['state']=='MANIFEST_RESOLVED'
        row['reference_parses']=audit[iid]['patches'][0]['git_parse_state']=='PARSES'
        paths=[ROSTER/'initial-controls-v2'/iid]
        if iid=='frictionlessdata_frictionless-py_pr1047':paths.insert(0,ROSTER/'initial-controls-frictionless1047-r1')
        row['state']='NOT_STARTED';row['initial_controls_passed']=False
        if iid in prepared and prepared[iid]['exit_code']!=0:
            row['state']='PREPARATION_UNSUPPORTED_PATCH_FORMAT'
            stage=json.loads((ROSTER/'input-staging/result.json').read_text())
            record=next(r for r in stage['rows'] if r['instance_id']==iid)
            source=Path(record['opaque_dir'])/'evaluator-only.json'
            if sha(source)!=record['files']['evaluator-only.json']['sha256']:raise ValueError('Opaque binding changed')
            data=json.loads(source.read_text())
            row['patch_format_metadata']={field:{'git_diff_header':data[field].lstrip().startswith('diff --git '),
                'unified_diff_header':data[field].lstrip().startswith('--- '),
                'email_patch_header':data[field].lstrip().startswith('From '),
                'empty':not data[field].strip()} for field in ('patch','f2p_patch')}
        for folder in paths:
            terminal=next((folder/name for name in ('result.json','failure.json') if (folder/name).exists()),None)
            if terminal:
                result=json.loads(terminal.read_text());row['state']=result['state'];row['initial_controls_passed']=result.get('controls_passed',False)
                row['arms']=[{k:v for k,v in arm.items() if k in ('arm','state','stage','passed','failed','expected','reason','f2p_failed','p2p_passed')} for arm in result.get('rows',[])]
                row['terminal_receipt']=str(terminal.relative_to(ROOT));bindings[row['terminal_receipt']]=sha(terminal)
                break
            elif (folder/'execution-start.json').exists():
                row['state']='WORKER_STARTED_TERMINAL_PENDING'
                break
        rows.append(row)
    client=docker.from_env()
    try:
        owned=client.containers.list(all=True,filters={'label':'gemma.recovery.owner=gemma-recovery-control-v2-20261012'})
        containers=[{'id':c.id,'status':c.status,'task':c.labels.get('gemma.recovery.task'),
                     'cpu_nanos':c.attrs['HostConfig']['NanoCpus'],'memory_bytes':c.attrs['HostConfig']['Memory'],
                     'gpu_requests':c.attrs['HostConfig'].get('DeviceRequests'),'runtime':c.attrs['HostConfig'].get('Runtime')} for c in owned]
    finally:client.close()
    result={'at_utc':stamp.isoformat(),'state':'CPU_ENVIRONMENT_CHECKPOINT','previous_goal_turn':'PROGRESS: corrected Docker metadata binding, original preparation failure retained.',
        'roster_tasks':len(rows),'initial_controls_passed':sum(r['initial_controls_passed'] for r in rows),'rows':rows,
        'reference_syntax_rejections':sum(not r['reference_parses'] for r in rows),'missing_images':sum(not r['image_resolved'] for r in rows),
        'batch_worker_pid':batch_start['pid'],'batch_process_live_observed':live,'batch_terminal_exists':(batch/'result.json').exists(),
        'owned_containers':containers,'free_c_drive_bytes':shutil.disk_usage('/mnt/c').free,
        'this_turn_cpu_unit_tests_passed':14,'this_turn_upstream_synthetic_patch_probe_cases':1,
        'raw_patch_bodies_displayed':0,'gpu_calls':0,'inference_calls':0,'paid_calls':0,'training':False,
        'source_hashes':bindings,'owner_gpu_hold':'Active until affirmative owner release. No restart.',
        'campaign_launchable':False,'remaining':['Finish every scheduled CPU control and classify infrastructure separately.',
            'Resolve source-patch format and unavailable-image issues under explicit future plans; no retries or replacements.',
            'Full runtime-state capture/restore and real serving/token verification.',
            'Teacher/provider, hard cost bound and eventual training admission.']}
    destination=ROOT/'eval/lora/recovery-review-20261012'/('collection-environment-checkpoint-'+stamp.strftime('%Y%m%dT%H%M%S')+'.json')
    with destination.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({'receipt':str(destination.relative_to(ROOT)),**{k:result[k] for k in ('roster_tasks','initial_controls_passed','reference_syntax_rejections','missing_images','batch_process_live_observed','batch_terminal_exists','owned_containers')}}))
    for row in rows:
        if 'patch_format_metadata' in row:print(json.dumps({'instance_id':row['instance_id'],'formats':row['patch_format_metadata']}))


if __name__=='__main__':main()
