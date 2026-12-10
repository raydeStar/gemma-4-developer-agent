"""Freeze a metadata-selected training roster and a separate copy of the v2 CPU control pipeline."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'eval/onpolicy-20261013'
WORK='/home/raydestar/gemma4-onpolicy-20261013'
REPOS=['gitpython-developers/GitPython','ipython/ipython','pypa/pip','mesonbuild/meson','ytdl-org/youtube-dl']
COUNTS={repo:50 for repo in REPOS}
DEPS={
 'GitPython':'gitdb==4.0.12\nsmmap==5.0.2\nddt==1.7.2',
 'ipython':'stack-data==0.6.3\ntraitlets==5.14.3\ndecorator==5.2.1\npexpect==4.9.0\nprompt-toolkit==3.0.51\npygments==2.19.2\njedi==0.19.2\nmatplotlib-inline==0.1.7\npytest-asyncio==0.23.8\ntestpath==0.6.0\npickleshare==0.7.5',
 'pip':'virtualenv==20.31.2\npretend==1.0.9\nscripttest==2.0\npytest-rerunfailures==14.0\npytest-xdist==3.6.1\npackaging==24.2\ntomli==2.2.1\ntrustme==1.2.1',
 'meson':'packaging==24.2\nninja==1.11.1.4\nPyYAML==6.0.2',
 'youtube-dl':'pycryptodome==3.23.0\nwebsockets==13.1\nrequests==2.32.3',
}

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    import pyarrow.parquet as pq
    from heldout_exclusions import is_heldout
    intake=json.loads((OUT/'intake.json').read_text())
    parquet=OUT/('source-'+intake['source_file'].split('/')[-1])
    if not parquet.exists():parquet=OUT/'source-train.parquet'
    assert sha(parquet)==intake['source_sha256']
    for rel,digest in intake['exclusion_inputs'].items():assert sha(ROOT/rel)==digest,rel
    eligible=json.loads((OUT/'eligible-metadata.json').read_text())
    source=OUT/'source';source.mkdir(exist_ok=False)
    roster=[];profiles={}
    for repo in REPOS:
        rows=sorted(eligible[repo],key=lambda r:(r['created_at'],r['instance_id']),reverse=True)[:COUNTS[repo]]
        assert len(rows)==COUNTS[repo]
        name=repo.rsplit('/',1)[1]
        for r in rows:
            assert not is_heldout(r)
            roster.append(dict(instance_id=name+'_'+r['instance_id'].rsplit('-',1)[1],source_instance_id=r['instance_id'],repo=repo,base_commit=r['base_commit'],created_at=r['created_at'],version=r.get('version','unspecified'),environment=name,status='dropped',reason='awaiting_validation',prefilter_reasons=[],validations=[]))
        profiles[name]=dict(repo=repo,recipe_source_instance='new_training_environment_recipe_20261013',requirements=DEPS[name],install_config={},target_kept=COUNTS[repo])
    assert len({r['instance_id'] for r in roster})==sum(COUNTS.values())
    (source/'metadata.json').write_text(json.dumps(roster,indent=2))
    (source/'environment-profiles.json').write_text(json.dumps(profiles,indent=2))
    (source/'repository-alias-exclusions-20261012.json').write_text(json.dumps({'repositories':[]}))
    mapping={r['source_instance_id']:r['instance_id'] for r in roster}
    available=set(pq.ParquetFile(parquet).schema_arrow.names)
    fields=[name for name in 'instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split() if name in available]
    # Only admitted training rows enter the sealed grader. No task body is printed.
    table=pq.read_table(parquet,columns=fields,filters=[('instance_id','in',list(mapping))])
    with (source/'tasks-all.jsonl').open('x') as f:
        for r in table.to_pylist():
            assert r.get('test_patch'), 'No grading without real test patches'
            r['instance_id']=mapping[r['instance_id']];r['hints_text']=''
            f.write(json.dumps(r)+'\n')
    copied={}
    for name in ['bootstrap.py','catalog.py','metadata_env.py','validate.py','grade_one.py','base_build_artifacts.py','workspace_sitecustomize.py','test_validation.py']:
        original=ROOT/'eval/heldout-v2'/name
        text=original.read_text().replace('/home/raydestar/gemma4-heldout-v2-20261011',WORK)
        # Namespaces change; the verifier and control acceptance criteria remain the v2 implementation.
        (OUT/name).write_text(text)
        copied[name]=dict(source_sha256=sha(original),staged_sha256=sha(OUT/name))
    plan=dict(state='CPU_PREPARATION_ONLY_NOT_ADMITTED',training_target=[200,300],candidate_count=250,repositories=REPOS,selection='50 newest eligible training rows per declared Python repository; metadata only, no outcome selection',intake_sha256=sha(OUT/'intake.json'),roster_sha256=sha(source/'metadata.json'),task_file_sha256=sha(source/'tasks-all.jsonl'),copied_pipeline=copied,work=WORK,validation='gold-1, empty-1, gold-2, empty-2; offline; each under300seconds; real assertions; infrastructure/collection errors fail admission',no_automatic_retries=True,model_calls=0,old_teacher_pipeline='PAUSED_NO_BUILDS_PULLS_CALLS',off_policy_sft='STOPPED_PRESERVE_ARTIFACTS',generation=dict(state='NOT_LAUNCHABLE',bundle='v4-locate-guard',bundle_decision='A rejected this bundle; owner generation-bundle decision needed before paid generation',engine='vllm0.19.1 scorer settings',attempts_per_task=3,max_kept_per_task=2,thought_loss=True,estimated_cu=50),training=dict(rank=16,learning_rate=5e-5,epochs=1,estimated_cu=20),evaluation=dict(estimated_cu=20,gate='beat base on heldout with no increase in timeouts'))
    (OUT/'plan.json').write_text(json.dumps(plan,indent=2))
    plan.update(candidate_count=len(roster),selection='Newest eligible rows up to the frozen per-repository counts; metadata only, no outcome selection',counts_by_repository=COUNTS)
    (OUT/'plan.json').write_text(json.dumps(plan,indent=2))
    print(f'{len(roster)} candidates frozen across {len(REPOS)} repositories; zero validated yet. The roster is not a diploma.')

if __name__=='__main__':main()
