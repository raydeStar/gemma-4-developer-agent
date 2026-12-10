"""Read-only CPU refresh of the already-tested frozen retained condition."""
import importlib.metadata as md
from pathlib import Path
import py_compile
import sys
from common import OUT, ROOT, load, save, sha, members


def main():
    assert sys.platform=='linux'
    continuation=load(OUT/'continuation.json')
    plan=load(OUT/'plan.json')
    prior=ROOT/continuation['prior_path']
    assert continuation['schedule']==['retained'] and continuation['vertex_usd']==0
    assert not (OUT/'local').exists(),'This control has not already run'
    assert not (prior/'local/retained').exists(),'Previously unrun control only'
    for rel,digest in load(prior/'code-freeze.json').items():
        assert sha(ROOT/rel)==digest,rel
    for name,record in load(OUT/'source-binding.json').items():
        assert sha(OUT/name)==record['sha256']==sha(ROOT/record['source']),name
    for rel,digest in load(OUT/'code-freeze.json').items():
        assert sha(ROOT/rel)==digest,rel
        if rel.endswith('.py'): py_compile.compile(str(ROOT/rel),doraise=True)
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    cpu=load(prior/'cpu-proof-v2.json')
    row=next(r for r in cpu['rows'] if r['cpu_condition']=='positive-retained')
    assert cpu['ready'] and row['recovery_pass'] and row['compaction_requests']==0 and not row['source_tool_ids_lost']
    old=load(prior/'startup-preflight.json')
    current={name:md.version(name) for name in old['packages']}
    assert current==old['packages']
    for path,digest in old['runtime_source_hashes'].items(): assert sha(Path(path))==digest,path
    for path,digest in plan['tokenizer_files'].items(): assert sha(ROOT/path.replace('\\','/'))==digest,path
    assert continuation['prior_gpu_seconds_today']+continuation['allocation_seconds']<=14400
    save(OUT/'startup-preflight.json',{'ready':True,'packages':current,'runtime_source_hashes':old['runtime_source_hashes'],
        'reused_cpu_proof_sha256':sha(prior/'cpu-proof-v2.json'),'inference_calls':0,'dispatch':['retained'],
        'source_binding_sha256':sha(OUT/'source-binding.json')})
    print('Frozen retained preflight passed. The witness statement has not been rewritten.')


if __name__=='__main__': main()
