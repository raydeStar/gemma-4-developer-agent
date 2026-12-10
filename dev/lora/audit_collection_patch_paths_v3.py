"""Static path-filter review of the same sixteen opaque inputs. No task retry."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

from collection_patch_paths import reference_without_tests
from heldout_exclusions import is_heldout
from source_intake import competition_exclusions
from stage_collection_inputs import test_ids

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    stage_path=ROSTER/'input-staging/result.json';roster_path=ROSTER/'roster.json'
    stage=json.loads(stage_path.read_text());roster={r['instance_id']:r for r in json.loads(roster_path.read_text())['selected']}
    excluded=competition_exclusions();out=ROSTER/'path-filter-v3-20261012';out.mkdir(exist_ok=False)
    bindings=[Path(__file__),Path(__file__).with_name('collection_patch_paths.py'),
              Path(__file__).with_name('heldout_exclusions.py'),Path(__file__).with_name('source_intake.py'),
              Path(__file__).with_name('stage_collection_inputs.py'),stage_path,roster_path]
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Static Git parsing/test-file filtering of unchanged selected source inputs; no applying patches or running task tests.',
          'source_hashes':{str(path.relative_to(ROOT)):sha(path) for path in bindings},'task_retries':0,'patch_bodies_displayed':0}
    with (out/'plan.json').open('x') as stream:json.dump(plan,stream,indent=2)
    rows=[]
    for record in stage['rows']:
        iid=record['instance_id'];metadata=roster[iid]
        if iid in excluded or is_heldout({'instance_id':iid,'repo':metadata['repository']}):
            raise ValueError('Reserved task rejected before opaque decoding')
        folder=Path(record['opaque_dir']);source=folder/'evaluator-only.json'
        if sha(source)!=record['files']['evaluator-only.json']['sha256']:raise ValueError('Opaque input changed')
        data=json.loads(source.read_text());row={'instance_id':iid}
        try:
            filtered,counts=reference_without_tests(data['patch'],data['f2p_patch'],test_ids(data['FAIL_TO_PASS'])+test_ids(data['PASS_TO_PASS']))
            if not filtered.strip():raise ValueError('Reference has no retained non-test change')
            dest=folder/'path-filter-v3';dest.mkdir(mode=0o700,exist_ok=False)
            with (dest/'reference-source-only.patch').open('x') as stream:stream.write(filtered)
            row.update(state='STATIC_FILTER_PASS',counts=counts,derived_patch_sha256=sha(dest/'reference-source-only.patch'))
        except ValueError as exc:
            row.update(state='STATIC_FILTER_REJECTED',reason=str(exc))
        rows.append(row)
    result={'state':'OPAQUE_STATIC_PATH_FILTER_REVIEW_FINISHED','at_utc':datetime.now(timezone.utc).isoformat(),'rows':rows,
        'selected_tasks':len(rows),'static_pass':sum(r['state']=='STATIC_FILTER_PASS' for r in rows),
        'static_rejected':sum(r['state']=='STATIC_FILTER_REJECTED' for r in rows),'task_retries':0,
        'containers_started':0,'task_test_invocations':0,'inference_calls':0,'training_admitted':False,'plan_sha256':sha(out/'plan.json')}
    with (out/'result.json').open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({key:value for key,value in result.items() if key!='rows'}))
    for row in rows:
        if row['instance_id'].startswith('dbt-labs_') or row['state']=='STATIC_FILTER_REJECTED':print(json.dumps(row))


if __name__=='__main__':main()
