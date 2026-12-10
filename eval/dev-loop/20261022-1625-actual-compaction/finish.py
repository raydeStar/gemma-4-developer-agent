"""Forensic closeout only: all model work is finished before this script runs."""
from datetime import datetime, timezone
import json
import socket
import sys
from common import OUT, ROOT, load, save, sha, members
sys.path.insert(0,str(ROOT/'tools'))
from trace_edit_detector import observation


def main():
    plan, close = load(OUT/'plan.json'), load(OUT/'local-closeout.json')
    readout = load(OUT/'synthetic-readout.json')
    for path,digest in load(OUT/'code-freeze.json').items(): assert sha(ROOT/path)==digest,path
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    with socket.socket() as sock: assert sock.connect_ex(('172.27.176.1',8022))!=0
    total=plan['prior_gpu_seconds_today']+close['owned_gpu_seconds']
    assert total<=14400
    mechanisms=[]
    local_guard_denials=0
    upstream_failures=0
    original=load(OUT/'fixture/files.json')
    for row in readout['rows']:
        folder=OUT/'local'/row['arm']
        trace=load(folder/'episode/trace.json')
        transport=[json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
        local_guard_denials+=sum(r['status']!=200 and not r.get('attempts') for r in transport)
        upstream_failures+=sum(r['status']!=200 and r.get('attempts',0)>0 for r in transport)
        events=[]
        for step in trace['steps']:
            for call in step.get('tool_calls',[]):
                obs=observation(step)
                record={'call':len(events)+1,'tool':call['function_name'],'arguments':call['arguments'],
                        'status':obs.get('status'),'exit_code':obs.get('exit_code'),'error_type':obs.get('error_type'),
                        'observation':obs}
                if call['function_name']=='edit_file':
                    args=call['arguments']
                    path=args.get('filepath','').removeprefix('/workspace/')
                    old=args.get('old_string','')
                    record['old_string_matches_original_source']=original.get(path,'').count(old) if old else None
                events.append(record)
        summary_events=[]
        for index,t in enumerate(transport):
            if t['kind']=='compaction':
                prior=transport[index-1] if index else {}
                summary_events.append({'proxy_request':index+1,'preceding_setup_call':prior.get('setup_number'),
                    'preceding_prompt_token_estimate':prior.get('synthetic_prompt_tokens'),
                    'summary_request':t['request'],'response':t.get('response'),
                    'next_request':transport[index+1]['request'] if index+1<len(transport) else None})
        mechanisms.append({'arm':row['arm'],'compactions':summary_events,'tool_events':events,
            'trace_sha256':sha(folder/'episode/trace.json'),'patch_sha256':sha(folder/'episode/agent.patch')})
    save(OUT/'mechanism-evidence.json',mechanisms)
    by={row['arm']:row for row in readout['rows']}
    compacted=by.get('compacted',{})
    retained=by.get('retained',{})
    reproduced=bool(compacted.get('failure_chain_reproduced'))
    differential=bool(reproduced and retained.get('recovery_pass'))
    observed_loss=bool(compacted.get('compaction_requests') and compacted.get('source_tool_ids_lost'))
    trigger=bool(observed_loss and retained.get('compaction_requests')==0 and not retained.get('source_tool_ids_lost'))
    decision='REPRODUCED_DIFFERENTIAL' if differential else ('REPRODUCED_WITHOUT_DIFFERENTIAL' if reproduced else ('NOT_REPRODUCED' if readout['complete'] and trigger else 'INCONCLUSIVE_TRIGGER_OR_INFRASTRUCTURE'))
    result={'created_utc':datetime.now(timezone.utc).isoformat(),'decision':decision,'complete':readout['complete'],
        'actual_compaction_source_loss_observed':observed_loss,'paired_trigger_gate':trigger,'failure_chain_reproduced':reproduced,'retained_control_recovered':retained.get('recovery_pass'),
        'distinct_synthetic_tasks':1,'conditions':2,'repeats':0,'rows':readout['rows'],
        'model_requests':sum(r.get('physical_model_calls',0) for r in readout['rows']),
        'output_tokens':sum(r.get('output_tokens',0) for r in readout['rows']),
        'local_guard_denials':local_guard_denials,'upstream_request_failures':upstream_failures,
        'owned_gpu_minutes_this_run':close['owned_gpu_seconds']/60,'owned_gpu_minutes_today':total/60,'remaining_gpu_minutes_today':(14400-total)/60,
        'vertex_usd':0,'api_usd':0,'cloud_allocation':0,'server_released':True,'full_panel_parked':True,
        'limitation':'Scripted late reading prelude and tokenizer-estimated usage; actual ADK compaction and live post-prelude model decisions. Local Q4_0/MTP stand-in, fixed order, one synthetic task and no repeat. No broad causal or leaderboard claim.'}
    save(OUT/'adjudication.json',result)
    table='\n'.join(f"{r['arm']}: grade={r['state']}, recovery={r['recovery_pass']}, compactions={r['compaction_requests']}, model requests={r['physical_model_calls']}/12, rejected edits={r['rejected_edits']}, budget denials={r['budget_denials']}, first executed edit={r['first_edit_call']}, verified checks={r['successful_agent_checks']}, tokens={r['output_tokens']}, agent seconds={r['agent_seconds']:.2f}" for r in readout['rows'])
    report=f'''Actual compaction diagnostic — October 22, 2026

Decision: {decision}
The exact reproduction rule requires actual compaction/source loss, a model-chosen
failed exact replacement, no successful edit before budget exhaustion, an empty
patch and independent FAIL. A token/request-limit or transport error is not a
reproduction. A differential additionally requires retained control recovery.

Design and boundaries
One wholly synthetic delivery-code task; no competition repository content.
Twenty identical scripted read/search tools are charged against the normal 28.
Their usage metadata uses CPU counts from the frozen Gemma tokenizer/template.
These are synthetic estimates, not generated model usage. No thresholds were
lowered: compacted uses 14336 tokens, retention 5, interval 5, overlap 2. Retained
disables compaction as the sole runtime difference. No proxy erases messages.
Actual summaries and all decisions after the prelude come from local Gemma.
At most 12 physical requests per episode including summaries; eight minutes,
concurrency one, retries disabled; one independent 25-minute release guard.
The unchanged v2 bundle and parked locator candidate remain hash-identical.

CPU validation
Five unit checks pass. Fixture baseline is 5 failed / 1 passed; a source-only
repair passes all six while preserving unrelated diagnostic behavior and tests.
Installed LlmEventSummarizer formatting demonstrably omits tool-result bodies.
Three CPU harness rehearsals passed their declared gates: actual compaction with
recovery, retained-source recovery, and deliberately scripted failure capture.
The first rehearsal exposed an adapter bug (counting tokenizer mapping keys,
not input IDs); its no-compaction receipts are preserved. Fixed before inference.
A Windows/WSL manifest path mismatch was also corrected before GPU allocation;
the previous freeze and repair receipt are retained. No model retries occurred.

Live results
{table}

Interpretation
Actual compaction and source loss observed: {observed_loss}.
Both conditions completed and passed the paired trigger check: {trigger}.
Exact live failure chain reproduced: {reproduced}.
Retained control recovery: {retained.get('recovery_pass')}.
Model behavior is separate from the deliberately scripted CPU failure.
The live compacted episode reread packets.py at tool 22 and channels.py at 23.
Exact source was available again, with five charged actions still remaining.
It then listed files, reread the advisory helper and tests, ran failing tests,
and searched again. Every tool result warned of the decreasing remaining budget.
At tool 29, get_status confirmed 28/28 used, zero patch bytes, and approximately
428 seconds still available. Tool 30 submitted an empty patch. No edit was tried.
The independent grader saw 5 failed / 1 passed. This is a late reading-loop
failure, not the required fabricated-old_string rejection sequence.

The 191-second late generation eventually completed; there was NO request
timeout or upstream HTTP failure. After empty submission a second real summary
used physical request 12. The proxy refused request 13 before sending it, as
planned. The harness recorded AGENT_INFRASTRUCTURE_ERROR for that local guard
denial. The empty submission predates this denial; the guard did not cause the
no-edit outcome. The retained condition was not launched under the stop rule.
Therefore the paired comparison is incomplete and causal attribution unresolved.

One artificial reading-heavy task and a fixed-order pair do not establish broad
compaction causality or locator lift. Read the saved mechanism evidence for the
actual summaries, source visibility, edit arguments, and alternative failures.
No post-result changes or repeat inference have been made. Full panel stays PARK.

Resources
{result['model_requests']} local requests, {result['output_tokens']} output tokens.
GPU allocation {result['owned_gpu_minutes_this_run']:.2f} minutes; today {result['owned_gpu_minutes_today']:.2f}/240;
remaining {result['remaining_gpu_minutes_today']:.2f} minutes. API $0, Vertex $0, no cloud allocation.
Owned server released and port closed. Saved traces, patches, grading summaries,
transport records, source/version hashes, original failures and restart evidence.
The librarian's testimony is filed; no competition paper has been reopened.
'''
    (OUT/'READOUT_2026-10-22.txt').write_text(report,encoding='utf-8')
    save(OUT/'evidence-hashes.json',{p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-hashes.json'})
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__': main()
