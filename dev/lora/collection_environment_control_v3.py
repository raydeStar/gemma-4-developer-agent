"""One frozen CPU environment control, with opaque evaluator inputs and no model.

Explicitly authorized single remediation attempts only. No automatic retries. Real task
stdout and test identities remain in the external opaque input directory.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import tarfile
import time
import uuid

from heldout_exclusions import is_heldout
from source_intake import competition_exclusions
from stage_collection_inputs import test_ids
from recovery_verification_v2 import classify,classify_initial_controls
from collection_image_identity import verify_image_identity
from collection_patch_paths import patch_sections,reference_without_tests

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
TASK=None
OUT=None
OWNER='gemma-recovery-control-v3-20261012'
PROPOSAL=ROSTER/'environment-remediation-v3-20261012/proposal.json'
AUTHORIZATION=PROPOSAL.parent/'owner-authorization.json'


def sha(data):return hashlib.sha256(data).hexdigest()


def write_new(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2);stream.write('\n')


def ensure_bound_prior_attempts(task_id,receipt_root,proposal):
    """Every old attempt stays accounted for; a new marker forbids another try."""
    if task_id not in proposal['task_ids']:raise ValueError('Task is outside remediation proposal')
    expected=proposal['prior_execution_markers'][task_id]
    actual={}
    for marker in receipt_root.glob('**/execution-start.json'):
        prior=json.loads((marker.parent/'plan.json').read_text())
        if prior.get('instance_id')==task_id:
            actual[str(marker.relative_to(ROOT))]=sha(marker.read_bytes())
    if actual!=expected:raise ValueError('Prior attempt set changed; another attempt is forbidden')


def validate_authorization(proposal_path,authorization_path):
    proposal=json.loads(proposal_path.read_text())
    authorization=json.loads(authorization_path.read_text())
    if (authorization.get('state')!='OWNER_AUTHORIZED_ONE_CPU_REMEDIATION_ATTEMPT'
            or authorization.get('proposal_sha256')!=sha(proposal_path.read_bytes())
            or authorization.get('task_ids')!=proposal['task_ids']
            or not isinstance(authorization.get('owner_message'),str) or not authorization['owner_message'].strip()):
        raise ValueError('Owner authorization does not match this exact CPU proposal')
    return sha(authorization_path.read_bytes())


def inputs():
    proposal=json.loads(PROPOSAL.read_text())
    ensure_bound_prior_attempts(TASK,ROSTER,proposal)
    roster=json.loads((ROSTER/'roster.json').read_text())
    planned=json.loads((ROSTER/'plan.json').read_text())
    if sha((ROSTER/'plan.json').read_bytes())!=roster['plan_sha256']:raise ValueError('Roster plan changed')
    for path,expected in planned['input_sha256'].items():
        if sha((ROOT/path).read_bytes())!=expected:raise ValueError('Eligibility binding changed')
    task=next(r for r in roster['selected'] if r['instance_id']==TASK)
    if task['instance_id'] in competition_exclusions() or is_heldout({'instance_id':TASK,'repo':task['repository']}):
        raise ValueError('Reserved task rejected before opaque input decoding')
    stage=json.loads((ROSTER/'input-staging/result.json').read_text())
    if stage['state']!='SOURCE_VERIFIED_INPUTS_STAGED_NOT_EXECUTED':raise ValueError('Source not verified')
    record=next(r for r in stage['rows'] if r['instance_id']==TASK)
    folder=Path(record['opaque_dir'])
    for name,binding in record['files'].items():
        data=(folder/name).read_bytes()
        if len(data)!=binding['bytes'] or sha(data)!=binding['sha256']:raise ValueError('Opaque input changed')
    setup=json.loads((folder/'setup.json').read_text())
    verifier=json.loads((folder/'evaluator-only.json').read_text())
    reviewed=json.loads((ROSTER/'input-staging/setup-template-review.json').read_text())
    if setup['pre_commands'].replace(task['parent_commit'],'BOUND_BASE_COMMIT')!=reviewed['template']:
        raise ValueError('Setup differs from reviewed common template')
    image=json.loads((ROSTER/'image-identities'/f'{TASK}.receipt.json').read_text())
    if image['state']!='MANIFEST_RESOLVED':raise ValueError('Image unresolved')
    return task,record,folder,setup,verifier,image


def prepare():
    task,record,folder,setup,verifier,image=inputs()
    f2p,p2p=test_ids(verifier['FAIL_TO_PASS']),test_ids(verifier['PASS_TO_PASS'])
    if not f2p or not p2p or set(f2p)&set(p2p):raise ValueError('Invalid control identities')
    reference,filtering=reference_without_tests(verifier['patch'],verifier['f2p_patch'],f2p+p2p)
    if not reference.strip():raise ValueError('Reference has no non-test change')
    OUT.parent.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=False)
    opaque=folder/'initial-controls-v3';opaque.mkdir(mode=0o700,exist_ok=False)
    (opaque/'reference-source-only.patch').write_text(reference)
    bound=[Path(__file__),Path(__file__).with_name('recovery_verification_v2.py'),
           Path(__file__).with_name('heldout_exclusions.py'),Path(__file__).with_name('source_intake.py'),
           Path(__file__).with_name('stage_collection_inputs.py'),
           Path(__file__).with_name('collection_image_identity.py'),
           Path(__file__).with_name('collection_patch_paths.py'),PROPOSAL,
           ROSTER/'plan.json',ROSTER/'roster.json',ROSTER/'input-staging/result.json',
           ROSTER/'input-staging/setup-template-review.json',ROSTER/'image-identities'/f'{TASK}.receipt.json',
           ROSTER/'image-identities'/f'{TASK}.manifest.json',ROSTER/'environment-metadata'/f'{TASK}.json']
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'FROZEN_CPU_INITIAL_CONTROL_PLAN',
        'instance_id':TASK,'repository':task['repository'],'base_commit':task['parent_commit'],'workdir':task['workdir'],
        'image':'aweaiteam/scaleswe@'+image['image_digest'],'config_digest':image['config_digest'],
        'source_hashes':{str(path.relative_to(ROOT)):sha(path.read_bytes()) for path in bound},
        'opaque_inputs':record['files'],'opaque_directory':str(opaque),
        'reference_filter':filtering,'reference_source_only_sha256':sha(reference.encode()),
        'f2p_count':len(f2p),'p2p_count':len(p2p),'schedule':['empty','reference'],
        'reference_condition':'Run only if empty has all declared F2P failed and all P2P passed, without infrastructure errors.',
        'cpu_cores':1,'memory_bytes':4294967296,'pids_limit':512,'network':'none','gpu_devices':0,'container_runtime':'runc',
        'setup_timeout_seconds':300,'verification_timeout_seconds':300,'max_containers':2,
        'minimum_free_disk_before_pull':32212254720,'maximum_reported_image_bytes':8589934592,
        'automatic_retry':False,'model_calls':0,'runner_version':3,'requires_explicit_owner_authorization':True,
        'image_identity_policy':'Require frozen registry digest, manifest/config relation, platform, workdir and rootfs; Docker Id may be the bound manifest or configuration digest.',
        'test_identity_policy':'Exact node IDs, one main phase each, explicit known subtest types and aggregate parent failures; no summary or marker fallback.',
        'setup_policy':'Reviewed source setup only in a newly owned no-mount task container. Every failure stops the attempt.',
        'output_policy':'Raw patch/test/output data stays outside workspace. User-facing receipts contain counts and hashes only.'}
    write_new(OUT/'plan.json',plan)
    print(json.dumps({'state':plan['state'],'task':TASK,'f2p':len(f2p),'p2p':len(p2p),'compressed_image_bytes':image['compressed_layer_bytes'],'filter_counts':filtering}),flush=True)


def upload(container,path,data):
    path=Path(path)
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w') as archive:
        entry=tarfile.TarInfo(path.name);entry.size=len(data);entry.mode=0o600
        archive.addfile(entry,io.BytesIO(data))
    if not container.put_archive(str(path.parent),buffer.getvalue()):raise RuntimeError('Container upload failed')


def download(container,path):
    stream,_=container.get_archive(path)
    body=b''.join(stream)
    if len(body)>33554432:raise ValueError('Report archive exceeds cap')
    with tarfile.open(fileobj=io.BytesIO(body)) as archive:
        files=[item for item in archive if item.isfile()]
        if len(files)!=1:raise ValueError('Expected one report file')
        return archive.extractfile(files[0]).read()


def execute():
    import docker
    authorization_sha256=validate_authorization(PROPOSAL,AUTHORIZATION)
    plan=json.loads((OUT/'plan.json').read_text())
    for path,expected in plan['source_hashes'].items():
        if sha((ROOT/path).read_bytes())!=expected:raise ValueError('Frozen control code/input changed')
    task,record,folder,setup,verifier,image=inputs()
    opaque=Path(plan['opaque_directory'])
    reference=(opaque/'reference-source-only.patch').read_bytes()
    if sha(reference)!=plan['reference_source_only_sha256']:raise ValueError('Reference binding changed')
    write_new(OUT/'execution-start.json',{'at_utc':datetime.now(timezone.utc).isoformat(),'plan_sha256':sha((OUT/'plan.json').read_bytes()),'pid':os.getpid(),
                                        'owner_authorization_sha256':authorization_sha256})
    client=docker.from_env(timeout=360);rows=[];created=[];started=time.monotonic()
    try:
        if client.containers.list(all=True,filters={'label':'gemma.recovery.owner='+OWNER}):
            raise ValueError('Another owned environment control still exists')
        if shutil.disk_usage('/mnt/c').free<plan['minimum_free_disk_before_pull']:raise ValueError('Insufficient disk headroom')
        last=0
        with (OUT/'pull-events.jsonl').open('x') as stream:
            for event in client.api.pull(plan['image'],stream=True,decode=True):
                stream.write(json.dumps(event)+'\n');stream.flush()
                if 'error' in event:raise RuntimeError('Image pull failed')
                if time.monotonic()-last>20:
                    print(json.dumps({'phase':'image_pull','status':event.get('status'),'progress':event.get('progressDetail',{})}),flush=True);last=time.monotonic()
        pulled=client.images.get(plan['image'])
        identity=verify_image_identity(pulled.attrs,image_reference=plan['image'],
            manifest_bytes=(ROSTER/'image-identities'/f'{TASK}.manifest.json').read_bytes(),
            config_metadata=json.loads((ROSTER/'environment-metadata'/f'{TASK}.json').read_text()),
            expected_workdir=plan['workdir'],maximum_reported_bytes=plan['maximum_reported_image_bytes'])
        write_new(OUT/'image-pull.json',{'at_utc':datetime.now(timezone.utc).isoformat(),**identity})
        f2p,p2p=test_ids(verifier['FAIL_TO_PASS']),test_ids(verifier['PASS_TO_PASS'])
        for arm in plan['schedule']:
            container=None;arm_dir=opaque/arm;arm_dir.mkdir(mode=0o700)
            row={'arm':arm,'state':'STARTED','stage':'container-create'};rows.append(row)
            def run(command,label,timeout=300):
                row['stage']=label
                print(json.dumps({'arm':arm,'phase':label}),flush=True)
                result=container.exec_run(['/bin/bash','-lc','timeout -k 5 '+str(timeout)+'s /bin/bash -lc '+shlex.quote(command)],
                    workdir=plan['workdir'],demux=True)
                stdout,stderr=result.output
                for suffix,data in (('stdout',stdout or b''),('stderr',stderr or b'')):
                    with (arm_dir/(label+'.'+suffix)).open('xb') as stream:stream.write(data)
                return result.exit_code,stdout or b'',stderr or b''
            try:
                container=client.containers.create(plan['image'],command=['sleep','infinity'],entrypoint=[],
                    working_dir=plan['workdir'],network_disabled=True,mem_limit=plan['memory_bytes'],memswap_limit=plan['memory_bytes'],
                    nano_cpus=1000000000,pids_limit=512,init=True,runtime=plan['container_runtime'],cap_drop=['ALL'],security_opt=['no-new-privileges:true'],
                    environment={'CUDA_VISIBLE_DEVICES':'','NVIDIA_VISIBLE_DEVICES':'void','OMP_NUM_THREADS':'1'},labels={'gemma.recovery.owner':OWNER,'gemma.recovery.task':TASK,'gemma.recovery.arm':arm})
                created.append(container.id);container.reload()
                if (container.attrs.get('Mounts') or container.attrs['HostConfig'].get('DeviceRequests')
                        or container.attrs['HostConfig'].get('Runtime')!='runc'):
                    raise ValueError('Unexpected mount or device request')
                if (container.attrs['Image'] not in (identity['manifest_digest'],identity['config_digest'])
                        or container.attrs['Config'].get('Image')!=plan['image']):
                    raise ValueError('Container image mismatch')
                container.start()
                code,_,_=run('test -d .git && test ! -L .git && test ! -e .git/commondir && test ! -s .git/objects/info/alternates','git-boundary',30)
                if code:raise RuntimeError('Unsupported Git storage boundary')
                code,_,_=run(setup['pre_commands'].strip().removesuffix('\\n'),'setup',300)
                if code:raise RuntimeError('Source setup failed')
                code,head,_=run('git rev-parse HEAD','head',30)
                if code or head.decode().strip()!=plan['base_commit']:raise RuntimeError('Base commit mismatch')
                code,refs,_=run('git for-each-ref --format="%(refname) %(objectname)"','refs',30)
                if code or refs.decode().strip()!='refs/heads/scaleswe '+plan['base_commit']:
                    raise RuntimeError('Unexpected accessible Git refs')
                code,unreachable,_=run('git fsck --no-reflogs --unreachable','git-integrity',90)
                if code or unreachable.strip():raise RuntimeError('Unexpected unreachable Git objects')
                if arm=='reference':
                    upload(container,'/tmp/recovery-reference.patch',reference)
                    code,_,_=run('git apply --check /tmp/recovery-reference.patch && git apply /tmp/recovery-reference.patch','reference-apply',60)
                    if code:raise RuntimeError('Reference patch application failed')
                if verifier['f2p_patch']:
                    patch_sections(verifier['f2p_patch'])
                    upload(container,'/tmp/recovery-tests.patch',verifier['f2p_patch'].encode())
                    code,_,_=run('git apply --check /tmp/recovery-tests.patch && git apply /tmp/recovery-tests.patch','test-apply',60)
                    if code:raise RuntimeError('Test patch application failed')
                if verifier['f2p_script']:
                    upload(container,plan['workdir']+'/test_fail_to_pass.py',verifier['f2p_script'].encode())
                nonce=str(uuid.uuid4())
                upload(container,'/tmp/recovery-verifier.py',Path(__file__).with_name('recovery_verification_v2.py').read_bytes())
                upload(container,'/tmp/recovery-config.json',json.dumps({'expected_ids':f2p+p2p,'nonce':nonce}).encode())
                code,_,_=run('python /tmp/recovery-verifier.py /tmp/recovery-config.json /tmp/recovery-report.json','verification',300)
                try:
                    report_body=download(container,'/tmp/recovery-report.json')
                    with (arm_dir/'report.json').open('xb') as stream:stream.write(report_body)
                    report=json.loads(report_body)
                except Exception:report=None
                verdict=classify(report,expected_ids=f2p+p2p,nonce=nonce,process_exit_code=code)
                with (arm_dir/'verdict.json').open('x') as stream:json.dump(verdict,stream,indent=2)
                row.update({k:v for k,v in verdict.items() if k!='outcomes'})
                row['f2p_failed']=sum(verdict['outcomes'].get(t)=='failed' for t in f2p)
                row['p2p_passed']=sum(verdict['outcomes'].get(t)=='passed' for t in p2p)
                row['process_exit_code']=code
                row['opaque_verdict_sha256']=sha((arm_dir/'verdict.json').read_bytes())
                if arm=='empty':
                    empty=verdict
                    if verdict['state']!='FAIL' or row['f2p_failed']!=len(f2p) or row['p2p_passed']!=len(p2p):break
                else:row['combined_control']=classify_initial_controls(empty,verdict,f2p_ids=f2p,p2p_ids=p2p)
            except Exception as exc:
                write_new(arm_dir/'exception.json',{'exception_type':type(exc).__name__,'message':str(exc)})
                row.update(state='ERROR',exception_type=type(exc).__name__)
                break
            finally:
                if container:
                    container.reload()
                    if container.labels.get('gemma.recovery.owner')!=OWNER:raise RuntimeError('Cleanup ownership mismatch')
                    row['container_id']=container.id
                    container.remove(force=True,v=True)
                    row['container_removed']=True
                write_new(OUT/(arm+'.json'),row)
                print(json.dumps({'arm':arm,**{k:v for k,v in row.items() if k in ('state','stage','passed','failed','expected','reason','exception_type')}}),flush=True)
        result={'state':'INITIAL_CONTROLS_FINISHED','at_utc':datetime.now(timezone.utc).isoformat(),'instance_id':TASK,
            'rows':rows,'scheduled_arms':2,'started_arms':len(rows),'unstarted_arms':plan['schedule'][len(rows):],
            'controls_passed':any(r.get('combined_control',{}).get('state')=='INITIAL_CONTROLS_PASS' for r in rows),
            'seconds':time.monotonic()-started,'model_calls':0,'gpu_devices':0,'paid_calls':0,
            'remaining_owned_containers':[c.id for c in client.containers.list(all=True,filters={'label':'gemma.recovery.owner='+OWNER})],
            'campaign_launchable':False}
        write_new(OUT/'result.json',result)
        print(json.dumps({'state':result['state'],'controls_passed':result['controls_passed'],'started_arms':len(rows),'remaining_owned_containers':result['remaining_owned_containers']}),flush=True)
    except Exception as exc:
        write_new(opaque/'execution-exception.json',{'exception_type':type(exc).__name__,'message':str(exc)})
        write_new(OUT/'failure.json',{'state':'CONTROL_PREPARATION_OR_EXECUTION_FAILED','exception_type':type(exc).__name__,
                                    'created_containers':created,'rows':rows,'seconds':time.monotonic()-started})
        raise SystemExit('CPU control stopped; receipt preserved: '+type(exc).__name__) from None
    finally:client.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','execute'])
    parser.add_argument('task_id');args=parser.parse_args()
    roster=json.loads((ROSTER/'roster.json').read_text())
    if args.task_id not in {row['instance_id'] for row in roster['selected']}:
        raise SystemExit('Only frozen-roster tasks are supported')
    TASK=args.task_id
    OUT=ROSTER/'initial-controls-v3'/TASK
    prepare() if args.action=='prepare' else execute()
