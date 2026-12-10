"""Read immutable outcomes, recompute gates, and close the authorized relaunch."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import socket
import subprocess
from prepare import OUT,ROOT,BASE,CAND,members,sha
from readout import TASKS,SCHEDULE,gate,stable,metrics

def load(name):return json.loads((OUT/name).read_text())
def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2)
def identity(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def main():
    plan=load('local-plan.json');auth=load('authorization.json');runtime=load('local-runtime.json');close=load('local-closeout.json')
    assert close['driver_exit']==0,'Do not label a failed driver a completed panel'
    assert members(BASE)==plan['baseline'] and members(CAND)==plan['candidate']
    assert all(sha(OUT/n)==h for n,h in plan['code'].items())
    assert all(sha(OUT/n)==h for n,h in plan['execution_driver'].items())
    assert all(sha(OUT/n)==h for n,h in load('source-binding.json').items())
    with socket.socket() as s:assert s.connect_ex(('172.27.176.1',8022))!=0,'Owned model listener remains active'
    stages={};audit=[]
    for stage in ['screen','repeat']:
        path=OUT/('local-'+stage)
        if not (path/'readout.json').exists():continue
        stored=json.loads((path/'readout.json').read_text());rows=[]
        for i,(task,arm) in enumerate(SCHEDULE):
            folder=path/f'{i+1}-{task}-{arm}';transport=path/(folder.name+'-transport')
            if not (folder/'metrics.json').exists():continue
            row=metrics(folder/'episode',transport)
            saved=json.loads((folder/'metrics.json').read_text())
            assert all(saved[k]==v for k,v in row.items()),'Metrics differ from raw receipts'
            rows.append(saved)
            trace=json.loads((folder/'episode/trace.json').read_text())
            calls=[json.loads(line) for line in (transport/'calls.jsonl').read_text().splitlines()]
            installed=[];lookups=[];denied=0;edits_rejected=0;tool_order=[];command_errors={}
            for step in trace['steps']:
                observation=step.get('observation',{}).get('content',{})
                if isinstance(observation,str):
                    try:observation=json.loads(observation)
                    except ValueError:observation={}
                if not isinstance(observation,dict):observation={}
                for call in step.get('tool_calls',[]):
                    name=call.get('function_name');args=call.get('arguments',{});tool_order.append(name)
                    if observation.get('error_type')=='BudgetExceeded':denied+=1
                    if observation.get('error_type')=='CommandError':
                        message=str(observation.get('error_message',''))
                        category=('syntax_or_indentation' if 'SyntaxError' in message or 'IndentationError' in message or 'syntax error' in message else ('entrypoint_unavailable_or_not_executable' if 'command not found' in message or 'cannot be directly executed' in message else 'other_nonzero_command'))
                        command_errors[category]=command_errors.get(category,0)+1
                    if name in ['edit_file','write_file'] and observation.get('status') not in ['ok','success']:edits_rejected+=1
                    if name=='run_skill_script' and args.get('skill_name')=='g4-locate':installed.append({'call':len(tool_order),'status':observation.get('status')})
                    if name=='run_command' and '/tmp/locate.py' in args.get('command',''):lookups.append({'call':len(tool_order),'status':observation.get('status'),'exit':observation.get('exit_code')})
            first=next((c['request'] for c in calls if c.get('attempts')),{'messages':[],'tools':[]})
            audit.append({'stage':stage,'task':task,'arm':arm,'locator_installations':installed,'locator_lookups':lookups,'budget_denials':denied,'rejected_edit_calls':edits_rejected,'command_error_categories':command_errors,
                'locator_instruction_transmitted':any('Calls 1-2: install and run g4-locate' in str(m.get('content','')) for m in first['messages']),
                'run_skill_script_declared':any(t.get('function',{}).get('name')=='run_skill_script' for t in first.get('tools',[])),
                'trace_sha256':sha(folder/'episode/trace.json'),'transport_sha256':sha(transport/'calls.jsonl')})
        computed=gate(rows);assert computed==stored['gate'],'Stored gate does not match recomputation'
        stages[stage]={'rows':rows,'gate':computed}
    assert 'screen' in stages
    screen=stages['screen'];g=screen['gate']
    assert len(screen['rows'])==8 and g['complete'],'Screen is incomplete; preserve it as infrastructure evidence'
    repeated=stable(screen['rows'],stages['repeat']['rows']) if 'repeat' in stages else None
    decision='KEEP_FOR_CONFIRMATION' if repeated and repeated['earns_runtime_confirmation'] else ('PARK' if not g['pass'] else 'INCONCLUSIVE')
    additional_seconds=datetime.fromisoformat(close['finished_utc']).timestamp()-runtime['start_epoch']
    cumulative_seconds=auth['prior_local_gpu_seconds']+additional_seconds
    assert cumulative_seconds<=14400
    totals={arm:{'resolved':sum(r['state']=='PASS' for r in screen['rows'] if r['arm']==arm),'attempted':4,
                 'agent_seconds':sum(r['agent_seconds'] for r in screen['rows'] if r['arm']==arm),
                 'model_calls':sum(r['physical_model_calls'] for r in screen['rows'] if r['arm']==arm),
                 'output_tokens':sum(r['output_tokens'] for r in screen['rows'] if r['arm']==arm)} for arm in ['control','candidate']}
    installations=sum(bool(a['locator_installations']) for a in audit if a['stage']=='screen' and a['arm']=='candidate')
    lookups=sum(bool(a['locator_lookups']) for a in audit if a['stage']=='screen' and a['arm']=='candidate')
    artifact={'at_utc':datetime.now(timezone.utc).isoformat(),'decision':decision,'screen':screen,'repeat':repeated,'totals':totals,'mechanism':audit,
      'local_gpu_seconds_this_relaunch':additional_seconds,'local_gpu_seconds_today':cumulative_seconds,'local_gpu_remaining_seconds_under_original_cap':14400-cumulative_seconds,
      'additional_api_usd':0,'vertex_usd':0,'colab_cu':0,'kaggle_gpu_hours':0,'owned_compute_released':True,'further_relaunches_authorized':False,
      'baseline_manifest_sha256':identity(plan['baseline']),'candidate_manifest_sha256':identity(plan['candidate']),'plan_sha256':sha(OUT/'local-plan.json'),
      'promotion_or_submission_authorized':False,'best_reported_competition_score':0.15}
    save('adjudication.json',artifact)
    pair_lines=[]
    for task in TASKS:
        a=next(r for r in screen['rows'] if r['task']==task and r['arm']=='control');b=next(r for r in screen['rows'] if r['task']==task and r['arm']=='candidate')
        pair_lines.append(f"{task:18} {a['state']:5} {b['state']:5} | edits {str(a['first_edit_call']):>4}/{str(b['first_edit_call']):<4} | calls {a['physical_model_calls']}/{b['physical_model_calls']} | output {a['output_tokens']}/{b['output_tokens']} | seconds {a['agent_seconds']:.2f}/{b['agent_seconds']:.2f}")
    text=f'''OCTOBER 22, 2026 — AUTHORIZED LOCAL RELAUNCH
Decision: {decision}

All eight scheduled attempts completed with valid grading, across four exposed tasks
and three repositories. The first run's infrastructure failure remains preserved in
../20261022-0947-body-agent/; it is not counted as a failed task or erased by this run.
The repaired exclusion-ledger preflight ran on WSL before GPU allocation. Prior live
synthetic checks were reused; no synthetic model episode was repeated.

Control ext-budgetaware-v2: {totals['control']['resolved']}/4 resolved.
Candidate v2-locator-bodies-20261022: {totals['candidate']['resolved']}/4 resolved.
Paired wins: {g['wins']}; losses: {g['losses']}; ties: {g['ties']}.
Incomplete pairs: {g['incomplete_pairs']}. Exact repeat run: {'repeat' in stages}.
Repeated wins: {repeated['stable_wins'] if repeated else []}.

Task               Control/Candidate; all paired values below are control/candidate
{chr(10).join(pair_lines)}

PREDECLARED GATE
Complete valid grading: {g['complete']}
Both historical solved controls preserved in both arms: {g['both_solved_controls_preserved']}
At least one candidate win and no loss: {bool(g['wins']) and not g['losses']}
Every joint-solve time/call/output ratio <=1.25: {g['within_cost']}
Per-pair ratios: {json.dumps(g['per_pair_cost_ratios'])}
Candidate protocol clean: {g['candidate_protocol_clean']}
Locator used before a winning edit: {g['locator_before_winning_edit']}
Repeat earned: {g['pass']}

MECHANISM AND LIMITS
Candidate traces show locator installation in {installations}/4 attempts and locator
lookup in {lookups}/4 attempts. Per-attempt activation, rejected edits, budget denials,
request/trace hashes and transmitted skill instructions are retained in adjudication.json.
No reference-derived file locations were supplied to the agent. Each attempt began
from its frozen clean repository snapshot. No task was substituted or retried.
The exact candidate/control content maps match the original build. Helper output stays
within 4,800 characters to preserve full bodies under the unchanged command cap of
5,000 characters; 8,000 remains the approved upper bound. Installation/lookup use the
ordinary tool budget. B00, tidy, LoRA and competition submissions were not modified.

This is a local GGUF Q4_0/MTP study, not competition QAT W4A16/vLLM confirmation.
The backend, template, commands and serving defaults match the earlier synthetic
readiness run. Requests use temperature .2, top_p .95, max output 8192; configured
thinking budget 4096, context 32768, one slot; server top_k 64/min_p .05 remain recorded
serving differences. Harness/tool/sampling/compaction/limits are frozen in local-plan.json.
Each attempt is capped at 28 executed tools, eight minutes and 80 model turns.
Physical model requests can exceed executed tools because of compaction, final replies
and tool calls rejected after the budget is exhausted. Such outcomes remain in evidence.
Agent-authored syntax errors and unavailable/non-executable CLI entrypoints occurred
in tool diagnostics; these are retained separately from valid final verifier outcomes.

RESOURCE AND SHUTDOWN RECEIPT
New cloud/API/Vertex spend: $0; Colab and Kaggle GPU use: zero.
This relaunch GPU allocation: {additional_seconds/60:.2f} minutes.
Earlier allocation: {auth['prior_local_gpu_seconds']:.2f} seconds.
Cumulative local GPU allocation today: {cumulative_seconds/60:.2f} minutes of 240.
Original-cap room: {(14400-cumulative_seconds)/60:.2f} minutes, not authorization for
another relaunch. The owned model process and listener have been released.
No repeat or confirmation may be dispatched unless the original gates pass.
No automatic relaunch, inference retry or overnight dependency remains.

PROVENANCE
Baseline content-manifest SHA256: {artifact['baseline_manifest_sha256']}
Candidate content-manifest SHA256: {artifact['candidate_manifest_sha256']}
Frozen plan SHA256: {artifact['plan_sha256']}
These content-manifest identities hash sorted member-to-SHA256 JSON, not submission ZIPs.
Full per-file evidence hashes are in evidence-hashes.json.

NEXT JUSTIFIED ACTION
Use the recorded mechanism and counterexamples to choose the next development question.
Do not infer competition improvement, general inferiority, or promotion from this small
local panel. If the comparator fails historical solved controls, calibration on this
backend remains a limitation. Preserve the frozen candidate rather than editing it to
the observed task outcomes. Best reported competition score remains 0.15.
The denominator has finally arrived; it does not require a victory speech.
'''
    with (OUT/'READOUT_2026-10-22.txt').open('x',encoding='utf-8') as f:f.write(text)
    inventory={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-hashes.json'}
    save('evidence-hashes.json',inventory)
    status=ROOT/'STATUS.md';content=status.read_text(encoding='utf-8')
    old=next(line for line in content.splitlines() if '11:03 MDT (Codex)' in line)
    local_time=datetime.now().strftime('%H:%M')
    line=f"**2026-10-22 {local_time} MDT (Codex) — CLOSED: [local relaunch readout](eval/dev-loop/20261022-1102-body-relaunch/READOUT_2026-10-22.txt).** {decision}: candidate {totals['candidate']['resolved']}/4 vs control {totals['control']['resolved']}/4, {len(g['wins'])}W/{len(g['losses'])}L; all 8 graded. Repeat earned={g['pass']}; GPU released, additional cloud spend $0."
    status.write_text(content.replace(old,line),encoding='utf-8',newline='\n')
    print(json.dumps({'decision':decision,'totals':totals,'gate':g,'gpu_minutes_today':cumulative_seconds/60,'evidence_files':len(inventory)},indent=2))

if __name__=='__main__':main()
