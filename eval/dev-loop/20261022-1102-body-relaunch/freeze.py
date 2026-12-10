"""Bind a panel only after backend readiness; never expose reference/test patches."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from prepare import OUT,ROOT,BASE,CAND,members,sha
from readout import TASKS,SCHEDULE

def ledger_path(value):
    # Receipts written on Windows must remain readable on the WSL execution host.
    relative=Path(value.replace('\\','/'))
    assert not relative.is_absolute() and '..' not in relative.parts,'Invalid ledger path'
    target=(ROOT/relative).resolve()
    assert target.is_relative_to(ROOT.resolve()),'Ledger path escapes workspace'
    return target

def build(backend,runtime):
    prior=json.loads((ROOT/'eval/dev-loop/20261022-0901-context-pair/plan.json').read_text())
    eligibility=json.loads((OUT/'eligibility.json').read_text())
    assert all(sha(ledger_path(s['path']))==s['current_sha256'] for s in eligibility['sources'])
    build=json.loads((OUT/'candidate-build-v2.json').read_text())
    assert members(BASE)==build['baseline'] and members(CAND)==build['candidate']
    rows=[]
    for iid in TASKS:
        r=next(x for x in prior['rows'] if x['task']==iid)
        row={k:r[k] for k in ['task','repo','historically_resolved','snapshot_sha256','task_row_sha256','python','environment','requirements_sha256']}
        pool=ROOT/'eval/lora-rft-20261016/pool'
        assert sha(pool/'snapshots'/f'{iid}.tgz')==row['snapshot_sha256']
        assert sha(pool/'env'/row['environment']/'requirements.lock')==row['requirements_sha256']
        rows.append(row)
    return {'state':'FROZEN_BEFORE_PANEL_INFERENCE','at_utc':datetime.now(timezone.utc).isoformat(),
        'backend':backend,'runtime':runtime,'candidate_path':str(CAND.relative_to(ROOT)),'baseline_path':str(BASE.relative_to(ROOT)),
        'baseline':build['baseline'],'candidate':build['candidate'],'rows':rows,
        'schedule':[{'task':t,'arm':a} for t,a in SCHEDULE],
        'limits':{'tool_calls':28,'minutes':8,'model_turns':80,'concurrency':1},
        'compaction':{'interval':5,'overlap':2,'token_threshold':14336,'event_retention':5},
        'repeat':{'complete_panel':True,'same_order':True,'conditional_gate':'readout.gate','no_retries':True},
        'eligibility_sha256':sha(OUT/'eligibility.json'),
        'code':{n:sha(OUT/n) for n in ['episode.py','strict_proxy.py','readout.py']},
        'no_reference_derived_locations':True,'all_tasks_exposed':True,'promotion_or_upload_authorized':False}

if __name__=='__main__':
    backend=sys.argv[1];runtime=json.loads(Path(sys.argv[2]).read_text())
    plan=build(backend,runtime)
    with (OUT/(backend+'-plan.json')).open('x') as f:json.dump(plan,f,indent=2)
    print('Panel frozen; the denominator has a proper lock.')
