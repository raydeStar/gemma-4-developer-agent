"""Stream pinned JSONL; admit identity before decoding any selected task body.

Opaque evaluator inputs live outside the workspace and are never printed or
passed to an agent. This stages inputs only; it executes no setup/test/model.
"""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re

from heldout_exclusions import is_heldout
from source_intake import competition_exclusions

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
REVISION='d8db20390a936bbda9c96d88b97cc4778dff1481'
SOURCE_BYTES=983654383
SOURCE_SHA256='44246e123df9ebfc6799c81326b638429e6200a793dc81615c7a0d101ef786c1'
URL='https://huggingface.co/datasets/AweAI-Team/Scale-SWE/resolve/'+REVISION+'/processed_to_upload.jsonl'
IDENTITY_FIELDS=('instance_id','user','repo','language','workdir','image_url')
DEST=Path('/home/raydestar/gemma4-recon/recovery-pilot-inputs-20261012')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump_new(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=True,indent=2);stream.write('\n')
    os.chmod(path,0o600)


def metadata_header(line):
    offset=0;result={}
    for name in IDENTITY_FIELDS:
        punctuation=rb'\{' if offset==0 else rb','
        pattern=rb'\s*'+punctuation+rb'\s*"'+name.encode()+rb'"\s*:\s*("(?:[^"\\]|\\.)*")'
        match=re.match(pattern,line[offset:])
        if not match:raise ValueError('Unexpected metadata-first source layout')
        result[name]=json.loads(match[1])
        if not result[name]:raise ValueError('Empty task identity')
        offset+=match.end()
    return result


def decode_selected(line,selected,admit):
    header=metadata_header(line)
    iid=header['instance_id']
    if iid not in selected:return None
    admit(header)
    expected=selected[iid]
    if any(header[name]!=expected[name] for name in IDENTITY_FIELDS):
        raise ValueError('Selected source identity differs from frozen roster')
    row=json.loads(line)
    for name in (*IDENTITY_FIELDS,'parent_commit','github_url'):
        if row[name]!=expected[name]:raise ValueError('Selected source binding differs from frozen roster')
    return row


def test_ids(value):
    if isinstance(value,str):value=json.loads(value) if value.strip() else []
    if not isinstance(value,list) or any(not isinstance(v,str) or not v for v in value):
        raise ValueError('Unsupported test identity encoding')
    if len(set(value))!=len(value):raise ValueError('Duplicate test identities')
    return value


def main():
    import requests
    if os.name!='posix':raise RuntimeError('Opaque staging uses the isolated POSIX data root')
    plan=json.loads((ROSTER/'plan.json').read_text())
    roster=json.loads((ROSTER/'roster.json').read_text())
    if sha(ROSTER/'plan.json')!=roster['plan_sha256']:raise ValueError('Roster plan changed')
    for path,expected in plan['input_sha256'].items():
        if sha(ROOT/path)!=expected:raise ValueError('Roster exclusion or source binding changed: '+path)
    selected={r['instance_id']:r for r in roster['selected']}
    if len(selected)!=16 or len(roster['repositories'])!=8:raise ValueError('Unexpected frozen cohort')
    banned=competition_exclusions()
    def admit(header):
        repo=header['user']+'/'+header['repo']
        if header['instance_id'] in banned or is_heldout({'instance_id':header['instance_id'],'repo':repo}):
            raise ValueError('Reserved identity rejected before source decoding')
    for row in selected.values():admit(row)
    ledger=ROSTER/'input-staging';ledger.mkdir(exist_ok=False)
    DEST.mkdir(mode=0o700,exist_ok=False)
    dump_new(ledger/'plan.json',{'at_utc':datetime.now(timezone.utc).isoformat(),
        'roster_sha256':sha(ROSTER/'roster.json'),'script_sha256':sha(Path(__file__)),
        'source_revision':REVISION,'source_url':URL,'expected_source_bytes':SOURCE_BYTES,
        'expected_source_sha256':SOURCE_SHA256,'selected_ids':list(selected),'opaque_destination':str(DEST),
        'decode_rule':'Only the six leading identity fields are decoded before selection and eligibility checks. Unselected bodies remain undecoded.',
        'agent_input_fields':['instance_id','repo','base_commit','workdir','problem_statement'],
        'evaluator_only_fields':['patch','f2p_patch','f2p_script','FAIL_TO_PASS','PASS_TO_PASS'],
        'max_line_bytes':16777216,'automatic_retry':False,'executes_setup_or_tests':False})
    digest=hashlib.sha256();byte_count=0;line_count=0;seen=set();records=[];buffer=b''
    def consume(line):
        nonlocal line_count
        if not line.strip():return
        line_count+=1
        row=decode_selected(line,selected,admit)
        if row is None:return
        iid=row['instance_id']
        if iid in seen:raise ValueError('Duplicate selected task in source')
        seen.add(iid);folder=DEST/iid;folder.mkdir(mode=0o700)
        with (folder/'source.json').open('xb') as stream:stream.write(line)
        os.chmod(folder/'source.json',0o600)
        agent={name:value for name,value in [('instance_id',iid),('repo',row['user']+'/'+row['repo']),
            ('base_commit',row['parent_commit']),('workdir',row['workdir']),('problem_statement',row['problem_statement'])]}
        verifier={name:row.get(name,'') for name in ('patch','f2p_patch','f2p_script','FAIL_TO_PASS','PASS_TO_PASS')}
        setup={name:row.get(name,'') for name in (*IDENTITY_FIELDS,'parent_commit','github_url','pre_commands')}
        dump_new(folder/'agent-input.json',agent);dump_new(folder/'evaluator-only.json',verifier);dump_new(folder/'setup.json',setup)
        f2p,p2p=test_ids(verifier['FAIL_TO_PASS']),test_ids(verifier['PASS_TO_PASS'])
        pre=setup['pre_commands']
        if not isinstance(pre,str):raise ValueError('Unsupported setup encoding')
        record={'instance_id':iid,'source_line':line_count,'opaque_dir':str(folder),
            'files':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in folder.iterdir()},
            'f2p_count':len(f2p),'p2p_count':len(p2p),'overlapping_test_ids':len(set(f2p)&set(p2p)),
            'reference_patch_present':bool(verifier['patch']),'test_patch_present':bool(verifier['f2p_patch']),
            'synthetic_test_script_present':bool(verifier['f2p_script']),
            'pre_commands_sha256':hashlib.sha256(pre.encode()).hexdigest(),'pre_commands_bytes':len(pre.encode()),
            'declared_base_commit_in_pre_commands':row['parent_commit'] in pre,'task_bodies_displayed':False}
        records.append(record);dump_new(ledger/(iid+'.json'),record)
        print(json.dumps({'selected_staged':len(records),'rows_seen':line_count,'source_bytes_received':byte_count}),flush=True)
    try:
        with requests.get(URL,stream=True,timeout=(20,45)) as response:
            response.raise_for_status()
            if response.status_code!=200:raise ValueError('Full source response required')
            for chunk in response.iter_content(1048576):
                digest.update(chunk);byte_count+=len(chunk)
                if byte_count>SOURCE_BYTES:raise ValueError('Source exceeds declared byte count')
                buffer+=chunk
                lines=buffer.split(b'\n');buffer=lines.pop()
                for line in lines:
                    if len(line)>16777216:raise ValueError('Source line exceeds cap')
                    consume(line)
                if len(buffer)>16777216:raise ValueError('Buffered source line exceeds cap')
            if buffer:consume(buffer)
        if byte_count!=SOURCE_BYTES or digest.hexdigest()!=SOURCE_SHA256:raise ValueError('Original source hash or length mismatch')
        if seen!=set(selected):raise ValueError('Missing selected task records')
        result={'state':'SOURCE_VERIFIED_INPUTS_STAGED_NOT_EXECUTED','at_utc':datetime.now(timezone.utc).isoformat(),
            'source_bytes':byte_count,'source_sha256':digest.hexdigest(),'source_rows':line_count,
            'selected_task_bodies_decoded':len(seen),'unselected_task_bodies_decoded':0,'task_bodies_displayed':0,
            'rows':records,'opaque_destination':str(DEST),'model_calls':0,'environment_controls_passed':0,'campaign_launchable':False}
        dump_new(ledger/'result.json',result)
        print(json.dumps({k:result[k] for k in ('state','source_rows','selected_task_bodies_decoded','unselected_task_bodies_decoded')}),flush=True)
    except Exception as exc:
        dump_new(ledger/'failure.json',{'state':'STAGING_INCOMPLETE','exception_type':type(exc).__name__,
            'source_bytes':byte_count,'source_rows':line_count,'selected_staged':len(records),'campaign_launchable':False})
        raise SystemExit('Input staging failed: '+type(exc).__name__+'; receipt preserved, no automatic retry') from None


if __name__=='__main__':main()
