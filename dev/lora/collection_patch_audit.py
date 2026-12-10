"""Read-only structural audit of opaque selected patches. Never apply or print them."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

from heldout_exclusions import is_heldout
from source_intake import competition_exclusions

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
HUNK=re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def sha(body):return hashlib.sha256(body).hexdigest()


def hunk_counts(patch):
    """Expose only hunk dimensions and line numbers, never source or test text."""
    rows=[];current=None
    for line_number,line in enumerate(patch.splitlines(),1):
        match=HUNK.match(line)
        if match or line.startswith('diff --git '):
            if current:rows.append(current)
            current=None
            if match:
                current={'header_line':line_number,'declared_old':int(match[2]) if match[2] is not None else 1,
                         'declared_new':int(match[4]) if match[4] is not None else 1,
                         'observed_old':0,'observed_new':0,'unprefixed_lines':0}
        elif current:
            if line.startswith(' '):current['observed_old']+=1;current['observed_new']+=1
            elif line.startswith('-'):current['observed_old']+=1
            elif line.startswith('+'):current['observed_new']+=1
            elif line.startswith('\\ No newline at end of file'):pass
            else:current['unprefixed_lines']+=1
    if current:rows.append(current)
    for row in rows:
        row['counts_match']=(row['declared_old']==row['observed_old'] and
                             row['declared_new']==row['observed_new'] and not row['unprefixed_lines'])
    return rows


def main():
    stage_path=ROSTER/'input-staging/result.json'
    stage=json.loads(stage_path.read_text())
    roster_path=ROSTER/'roster.json'
    roster={r['instance_id']:r for r in json.loads(roster_path.read_text())['selected']}
    if {r['instance_id'] for r in stage['rows']}!=set(roster):raise ValueError('Staging roster mismatch')
    exclusions=competition_exclusions()
    out=ROSTER/'patch-framing-audit-20261012';out.mkdir(exist_ok=False)
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'roster_sha256':sha(roster_path.read_bytes()),
          'staging_sha256':sha(stage_path.read_bytes()),'script_sha256':sha(Path(__file__).read_bytes()),
          'scope':'All sixteen already staged selected tasks; read patch structure and git apply --numstat only. No task execution or mutation.',
          'reference_patch_changes':False,'task_retries':0,'patch_bodies_displayed':0}
    (out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    rows=[]
    for record in stage['rows']:
        iid=record['instance_id'];task=roster[iid]
        if iid in exclusions or is_heldout({'instance_id':iid,'repo':task['repository']}):
            raise ValueError('Reserved task rejected before opaque decoding')
        folder=Path(record['opaque_dir']);source=folder/'evaluator-only.json'
        if sha(source.read_bytes())!=record['files']['evaluator-only.json']['sha256']:
            raise ValueError('Opaque source binding changed')
        data=json.loads(source.read_text());patches=[]
        opaque=folder/'patch-framing-audit';opaque.mkdir(mode=0o700,exist_ok=False)
        for field in ('patch','f2p_patch'):
            body=data[field].encode();hunks=hunk_counts(data[field])
            check=subprocess.run(['git','apply','--numstat','--allow-empty','-'],input=body,
                                 capture_output=True,cwd=opaque,timeout=30,check=False)
            for label,payload in (('stdout',check.stdout),('stderr',check.stderr)):
                (opaque/(field+'.'+label)).write_bytes(payload)
            errors=check.stderr.decode(errors='replace')
            patches.append({'field':field,'bytes':len(body),'sha256':sha(body),'ends_newline':body.endswith(b'\n'),
                'hunks':hunks,'mismatched_hunks':sum(not r['counts_match'] for r in hunks),
                'git_numstat_exit':check.returncode,'stderr_sha256':sha(check.stderr),
                'error_categories':{s:errors.count(s) for s in ('corrupt patch','patch fragment without header',
                    'unrecognized input','invalid path','error:') if s in errors}})
        rows.append({'instance_id':iid,'patches':patches})
    result={'state':'SELECTED_PATCH_FRAMING_AUDITED','at_utc':datetime.now(timezone.utc).isoformat(),
            'task_count':len(rows),'rows':rows,
            'reference_git_parse_failures':sum(r['patches'][0]['git_numstat_exit']!=0 for r in rows),
            'test_patch_git_parse_failures':sum(r['patches'][1]['git_numstat_exit']!=0 for r in rows),
            'task_executions':0,'patches_modified':0,'gpu_calls':0,'inference_calls':0,
            'plan_sha256':sha((out/'plan.json').read_bytes())}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
    for row in rows:
        bad=[{'field':p['field'],'mismatched_hunks':p['mismatched_hunks'],'git_numstat_exit':p['git_numstat_exit']}
             for p in row['patches'] if p['git_numstat_exit'] or p['mismatched_hunks']]
        if bad:print(json.dumps({'instance_id':row['instance_id'],'structural_findings':bad}))


if __name__=='__main__':main()
