"""Refresh frozen CPU evidence and test the two-condition dispatch admission."""
import importlib.metadata as md
from pathlib import Path
import py_compile
import sys
from common import OUT, ROOT, load, save, sha, members
from run_pair import can_continue
from host_resource import validate_snapshot
import time


def main():
    assert sys.platform=='linux'
    continuation=load(OUT/'continuation.json')
    plan=load(OUT/'plan.json')
    original=ROOT/continuation['frozen_episode_source']
    repaired=ROOT/continuation['repaired_backend_source']
    assert continuation['schedule']==['compacted','retained'] and not (OUT/'local').exists()
    for prior in [original,repaired]:
        for rel,digest in load(prior/'evidence-hashes.json').items(): assert sha(prior/rel)==digest,rel
    for name,record in load(OUT/'source-binding.json').items():
        assert sha(OUT/name)==record['sha256']==sha(ROOT/record['source']),name
    for rel,digest in load(OUT/'code-freeze.json').items():
        assert sha(ROOT/rel)==digest,rel
        if rel.endswith('.py'): py_compile.compile(str(ROOT/rel),doraise=True)
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    cpu=load(original/'cpu-proof-v2.json')
    assert cpu['ready'] and load(original/'cpu-unit-results-v2.json')['ready']
    retained=next(r for r in cpu['rows'] if r['cpu_condition']=='positive-retained')
    compacted=next(r for r in cpu['rows'] if r['cpu_condition']=='positive-compacted')
    assert retained['recovery_pass'] and retained['compaction_requests']==0 and not retained['source_tool_ids_lost']
    assert compacted['recovery_pass'] and compacted['compaction_requests']>0 and compacted['source_tool_ids_lost']
    old=load(repaired/'startup-preflight.json')
    current={name:md.version(name) for name in old['packages']}
    assert current==old['packages']
    for path,digest in old['runtime_source_hashes'].items(): assert sha(Path(path))==digest,path
    for path,digest in plan['tokenizer_files'].items(): assert sha(ROOT/path.replace('\\','/'))==digest,path
    assert continuation['prior_gpu_seconds_today']+continuation['allocation_seconds']<=14400
    assert continuation['allocation_seconds']==1500 and continuation['retries']==0
    ok={'attempts':1,'status':200,'response':{'usage':{'completion_tokens':1}}}
    cap={'attempts':0,'status':502,'error':'Physical request cap reached'}
    checks={
        'valid_pass_can_continue':can_continue({'state':'PASS'},[ok]),
        'valid_fail_can_continue':can_continue({'state':'FAIL'},[ok]),
        'known_local_cap_keeps_other_scheduled_arm':can_continue({'state':'AGENT_INFRASTRUCTURE_ERROR'},[ok]*12+[cap]),
        'upstream_error_stops':not can_continue({'state':'AGENT_INFRASTRUCTURE_ERROR'},[{'attempts':1,'status':502}]),
        'missing_usage_stops':not can_continue({'state':'PASS'},[{'attempts':1,'status':200}]),
        'unknown_local_error_stops':not can_continue({'state':'AGENT_INFRASTRUCTURE_ERROR'},[ok]*12+[dict(cap,error='unknown')]),
        'over_cap_stops':not can_continue({'state':'PASS'},[ok]*13),
        'empty_transport_stops':not can_continue({'state':'FAIL'},[]),
    }
    assert all(checks.values()),checks
    host_tests={}
    now=time.time()
    for label,snapshot,expected in [
        ('fresh_clear',{'at':now,'status':'ok','unreal_active':False},True),
        ('active_rejected',{'at':now,'status':'ok','unreal_active':True},False),
        ('stale_rejected',{'at':now-20,'status':'ok','unreal_active':False},False),
        ('future_rejected',{'at':now+20,'status':'ok','unreal_active':False},False),
        ('unknown_rejected',{'at':now,'status':'ok','unreal_active':None},False),
        ('inventory_error_rejected',{'at':now,'status':'error','unreal_active':False},False),
    ]:
        try:
            validate_snapshot(snapshot,now)
            accepted=True
        except AssertionError:
            accepted=False
        host_tests[label]=accepted==expected
    assert all(host_tests.values()),host_tests
    probe=load(OUT/'cpu-host-probe.json')
    assert probe['status']=='ok' and probe['unreal_active'] is False
    receipt={'ready':True,'packages':current,'runtime_source_hashes':old['runtime_source_hashes'],
        'reused_cpu_proof_sha256':sha(original/'cpu-proof-v2.json'),'dispatch_checks':checks,'host_guard_checks':host_tests,'native_windows_probe_read_by_wsl':True,
        'inference_calls':0,'dispatch':continuation['schedule'],'source_binding_sha256':sha(OUT/'source-binding.json')}
    target=OUT/'startup-preflight.json'
    if target.exists():
        assert load(target)==receipt
        save(OUT/f'cpu-refresh-{time.time_ns()}.json',receipt)
    else:
        save(target,receipt)
    print('Frozen pair preflight passed: 8 dispatch checks and prior real-compaction CPU proof. No goalposts moved.',flush=True)


if __name__=='__main__': main()
