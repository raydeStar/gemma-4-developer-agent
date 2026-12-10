"""Recompute the unchanged gates from saved traces and account for every attempt."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import socket
from prepare import OUT, ROOT, BASE, CAND, members, sha
from readout import TASKS, SCHEDULE, metrics, gate, stable


def load(name):
    return json.loads((OUT / name).read_text())


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)


def main():
    plan = load('local-plan.json')
    auth = load('authorization.json')
    runtime = load('local-runtime.json')
    close = load('local-closeout.json')
    assert members(BASE) == plan['baseline'] and members(CAND) == plan['candidate']
    for n, digest in {**plan['code'], **plan['execution_driver'], **load('source-binding.json')}.items():
        assert sha(OUT / n) == digest, n
    with socket.socket() as sock:
        assert sock.connect_ex(('172.27.176.1', 8022)) != 0, 'Owned listener remains active'
    stages, audit = {}, []
    for stage in ['screen', 'repeat']:
        path = OUT / ('local-' + stage)
        if not path.exists():
            continue
        rows = []
        for index, (task, arm) in enumerate(SCHEDULE):
            folder = path / f'{index+1}-{task}-{arm}'
            transport = path / (folder.name + '-transport')
            if not (folder / 'metrics.json').exists():
                continue
            saved = json.loads((folder / 'metrics.json').read_text())
            if (folder / 'episode/result.json').exists():
                recomputed = metrics(folder / 'episode', transport)
                assert all(saved[k] == v for k,v in recomputed.items())
            rows.append(saved)
            if not (folder / 'episode/trace.json').exists():
                continue
            trace = json.loads((folder / 'episode/trace.json').read_text())
            tools, startup, rejected, denials = [], [], [], 0
            for step in trace['steps']:
                observation = step.get('observation', {}).get('content', {})
                if isinstance(observation, str):
                    try: observation = json.loads(observation)
                    except ValueError: observation = {'text':observation}
                if not isinstance(observation, dict): observation = {}
                for call in step.get('tool_calls', []):
                    name, args = call.get('function_name'), call.get('arguments', {})
                    tools.append(name)
                    if observation.get('error_type') == 'BudgetExceeded': denials += 1
                    if name in ['edit_file', 'write_file'] and observation.get('status') not in ['ok', 'success']:
                        rejected.append(len(tools))
                    if name in ['load_skill', 'run_skill_script'] or (name == 'run_command' and '/tmp/locate.py' in args.get('command', '')):
                        startup.append({'call':len(tools), 'name':name, 'status':observation.get('status'),
                                        'error_type':observation.get('error_type'), 'exit_code':observation.get('exit_code')})
            audit.append({'stage':stage,'task':task,'arm':arm,'first_three_tools':tools[:3], 'startup_events':startup,
                          'load_install_lookup_first':tools[:3] == ['load_skill','run_skill_script','run_command'],
                          'locator_body_before_edit':saved.get('locator_before_edit'), 'first_edit_call':saved.get('first_edit_call'),
                          'budget_denials':denials, 'rejected_edits':rejected, 'agent_error':saved.get('agent_error'),
                          'trace_sha256':sha(folder/'episode/trace.json'),'transport_sha256':sha(transport/'calls.jsonl')})
        stages[stage] = {'rows':rows,'gate':gate(rows)}
        if (path / 'readout.json').exists():
            assert json.loads((path/'readout.json').read_text())['gate'] == stages[stage]['gate']
    screen = stages.get('screen', {'rows':[], 'gate':gate([])})
    g = screen['gate']
    repeated = stable(screen['rows'], stages['repeat']['rows']) if 'repeat' in stages else None
    decision = ('INCONCLUSIVE' if not g['complete'] or close.get('driver_exit') != 0 else
                'PARK' if not g['pass'] else
                'KEEP_FOR_CONFIRMATION' if repeated and repeated['earns_runtime_confirmation'] else 'INCONCLUSIVE')
    elapsed = datetime.fromisoformat(close['finished_utc']).timestamp() - runtime['start_epoch']
    total = auth['prior_local_gpu_seconds'] + elapsed
    assert total <= 14400
    counts = {stage:{arm:{'pass':sum(r['state']=='PASS' for r in data['rows'] if r['arm']==arm),
                         'fail':sum(r['state']=='FAIL' for r in data['rows'] if r['arm']==arm),
                         'error_or_incomplete':sum(r['state'] not in ['PASS','FAIL'] for r in data['rows'] if r['arm']==arm),
                         'recorded':sum(r['arm']==arm for r in data['rows']), 'scheduled':4}
                    for arm in ['control','candidate']} for stage,data in stages.items()}
    result = {'at_utc':datetime.now(timezone.utc).isoformat(),'decision':decision,'stages':stages,'counts':counts,
              'repeat':repeated,'mechanism':audit,'local_gpu_seconds_this_run':elapsed,'local_gpu_seconds_today':total,
              'remaining_local_gpu_seconds':14400-total,'additional_api_usd':0,'vertex_usd':0,'colab_cu':0,'kaggle_gpu_hours':0,
              'owned_compute_released':True,'automatic_relaunch':False,'promotion_or_submission':False,'best_reported_competition_score':0.15,
              'candidate_manifest_sha256':hashlib.sha256(json.dumps(plan['candidate'],sort_keys=True).encode()).hexdigest(),
              'plan_sha256':sha(OUT/'local-plan.json'),'screen_deadline_utc':auth['screen_deadline_utc'],'repeat_deadline_utc':auth['repeat_deadline_utc']}
    if (OUT/'mechanism-review.json').exists():
        supplemental = load('mechanism-review.json')
        result['supplemental_mechanism_review'] = {
            'path':'mechanism-review.json', 'sha256':sha(OUT/'mechanism-review.json'),
            'metric_corrections':[r for r in supplemental['rows'] if r['metric_correction']],
            'repeat_gate_with_writelines_detection':supplemental['gate_with_writelines_detection']['pass']}
    save('adjudication.json', result)
    table = []
    for stage,data in stages.items():
        for task in TASKS:
            pair = {r['arm']:r for r in data['rows'] if r['task']==task}
            a,b = pair.get('control',{}),pair.get('candidate',{})
            table.append(f"{stage:6} {task:18} {a.get('state','NOT_RUN'):10} {b.get('state','NOT_RUN'):10} | first edit {a.get('first_edit_call')}/{b.get('first_edit_call')} | requests {a.get('physical_model_calls')}/{b.get('physical_model_calls')} | output tokens {a.get('output_tokens')}/{b.get('output_tokens')}")
    content = f'''October 22, 2026: activation-fixed four-task paired local screen

Decision: {decision}
Candidate: v2-locator-activation-20261022, exact synthetic-proven bytes.
Comparator: unchanged ext-budgetaware-v2. B00 unchanged.

Counts (PASS, valid FAIL, infrastructure/incomplete and missing kept separate):
{json.dumps(counts, indent=2)}

Stage  Task               Control    Candidate  | all pairs control/candidate
{chr(10).join(table)}

Original gates, recomputed without relaxation:
{json.dumps({s:d['gate'] for s,d in stages.items()},indent=2)}
Exact repeat recorded: {'repeat' in stages}.
Repeated wins: {repeated['stable_wins'] if repeated else []}.

Mechanism evidence
{json.dumps(audit,indent=2)}

Supplemental trace review (mechanism-review.json) retains the original metrics
and adds detection of successful Python writelines() edits. The frozen regex
misses that spelling. Original and supplemented gate calculations are both
saved; no frozen driver, acceptance threshold or source verdict is rewritten.
Trace call indices include metadata loading and submission, beyond the normal
counter: installation and lookup are charged to the preserved 28-action limit.
Physical model-request totals include the metadata exchange as well.

Frozen design and limits
Four already-exposed tasks, three repositories, original alternating order:
click A/B, Werkzeug B/A, cfn-lint_3947 A/B, cfn-lint_4023 B/A.
Every attempt starts from its frozen clean snapshot. Fresh metadata-only
exclusion checks and exact dependency checks passed on the WSL execution host.
No historical trace locations or reference answers supplied to the agent.
28 executed tools, eight minutes, 80 turns, concurrency one, zero retries.
Model-generated budget denials and termination messages are retained above.
All original repeat gates remain unchanged, including BOTH solved controls,
at least one win/no losses, all three <=1.25 joint-solve ratios, and locator
use before a winning edit. A repeat must use the entire unchanged panel.
The local launch estimate reserves {auth['full_panel_reserve_seconds']/60:.0f} minutes for a complete panel:
eight full eight-minute agent allowances plus twelve minutes for setup/grading.
This replaces an overly conservative blanket two-hour estimate before inference;
no attempt/grader timeout or result gate was changed. schedule-amendment.json
preserves the estimate calculation and the explicit owner cutoff extension.
Screen cutoff: {auth['screen_deadline_utc']}; repeat cutoff: {auth['repeat_deadline_utc']}.
Any explicit scheduling amendment is preserved separately from the original receipt.

Runtime and scope
Same local Q4_0 llama.cpp/MTP backend and serving defaults as the synthetic proof.
This is not the competition QAT/vLLM stack. Temperature .2, top_p .95,
max_output_tokens 8192, reasoning budget 4096, context 32768; default top_k 64
and min_p .05 remain serving differences. Exact files/defaults/packages, tools,
compaction settings, evaluator and driver are bound in local-plan.json.
No task substitution, automatic retry, hidden-answer inspection, candidate
editing after outcomes, submission, promotion, LoRA or Vertex work occurred.
These four exposed tasks cannot establish broad or private-set improvement.
Best reported competition score remains 0.15.

Resource and closeout
This allocation: {elapsed/60:.2f} minutes. Total today: {total/60:.2f}/240 minutes.
Remaining under original GPU cap: {(14400-total)/60:.2f} minutes.
Additional API $0; Vertex $0; Colab 0 CU; Kaggle GPU 0 hours.
Owned model process released; its listener verified closed. No overnight dependency.
Candidate manifest SHA256: {result['candidate_manifest_sha256']}
Plan SHA256: {result['plan_sha256']}
Full artifact hashes: evidence-hashes.json.

Next action: follow the decision and its failed gates. A PARK result earns no
repeat or confirmation. An INCONCLUSIVE result is preserved without an automatic
relaunch. KEEP_FOR_CONFIRMATION supports reviewing the original conditional
competition-stack confirmation allowance, not a submission or promotion.
The butler records the losses as carefully as the wins.
'''
    with (OUT / 'READOUT_2026-10-22.txt').open('x', encoding='utf-8') as f: f.write(content)
    save('evidence-hashes.json', {p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-hashes.json'})
    status = ROOT / 'STATUS.md'
    s = status.read_text(encoding='utf-8')
    line = f"**2026-10-22 {datetime.now():%H:%M} MDT (Codex) â€” CLOSED: [activation paired screen](eval/dev-loop/20261022-1417-activation-screen/READOUT_2026-10-22.txt).** {decision}; {len(g['wins'])}W/{len(g['losses'])}L, {len(screen['rows'])}/8 recorded; repeat={bool(repeated)}. GPU released; Vertex/API spend $0.\n\n"
    existing = next((x for x in s.splitlines() if '20261022-1417-activation-screen' in x), None)
    updated = s.replace(existing, line.strip(), 1) if existing else s.replace('## Lanes\n\n', '## Lanes\n\n'+line, 1)
    status.write_text(updated, encoding='utf-8', newline='\n')
    print(json.dumps({'decision':decision,'counts':counts,'screen_gate':g,'gpu_minutes_today':total/60},indent=2))


if __name__ == '__main__':
    main()
