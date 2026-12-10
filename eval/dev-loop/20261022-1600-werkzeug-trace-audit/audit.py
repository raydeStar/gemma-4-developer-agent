"""Audit existing exposed-task traces without executing model-generated commands."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
CURRENT = ROOT/'eval/dev-loop/20261022-1417-activation-screen'
PRIOR = ROOT/'eval/dev-loop/20261022-1102-body-relaunch'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text())


def save(name, value):
    with (OUT/name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)


def flatten(trace):
    rows=[]
    for step in trace['steps']:
        obs=step.get('observation',{}).get('content',{})
        if isinstance(obs,str):
            try: obs=json.loads(obs)
            except ValueError: obs={'text':obs}
        if not isinstance(obs,dict): obs={}
        for call in step.get('tool_calls',[]):
            rows.append({'call':len(rows)+1,'name':call['function_name'],'args':call['arguments'],'observation':obs})
    return rows


def attempt(base, name):
    folder=base/'local-screen'/name
    episode=folder/'episode'
    calls=flatten(load(episode/'trace.json'))
    transport=base/'local-screen'/(name+'-transport')/'calls.jsonl'
    model=[json.loads(s) for s in transport.read_text().splitlines()]
    compactions=[]
    for row in model:
        messages=row['request']['messages']
        if len(messages)==1 and 'The following is a conversation history' in str(messages[0].get('content','')):
            compactions.append({'physical_request':row['request_number'],'input_tokens':row['response']['usage']['prompt_tokens'],
                                'output_tokens':row['response']['usage']['completion_tokens'],'response_sha256':hashlib.sha256(json.dumps(row['response'],sort_keys=True).encode()).hexdigest()})
    summary=load(episode/'result.json')
    summary.update({'name':name,'trace_sha256':sha(episode/'trace.json'),'transport_sha256':sha(transport),
                    'tool_exchanges':len(calls),'read_file_calls':sum(c['name']=='read_file' for c in calls),
                    'grep_search_calls':sum(c['name']=='run_command' and re.match(r'grep\s',c['args'].get('command','')) is not None for c in calls),
                    'compactions':compactions,'physical_requests':len(model),
                    'input_tokens':sum(r['response']['usage']['prompt_tokens'] for r in model),
                    'output_tokens':sum(r['response']['usage']['completion_tokens'] for r in model),
                    'transport_errors':sum(r.get('status')!=200 for r in model),
                    'errors':[{'call':c['call'],'tool':c['name'],'error_type':c['observation'].get('error_type'),'message':c['observation'].get('error_message')} for c in calls if c['observation'].get('error_type')]})
    return summary,calls,model


def parse_only(command):
    # -n parses stdin without executing a command, substitution, write, or test.
    proc=subprocess.run(['wsl.exe','-d','Ubuntu-22.04','--exec','/bin/bash','--noprofile','--norc','-n'],
                        input=command,text=True,encoding='utf-8',capture_output=True,timeout=20)
    return {'command_sha256':hashlib.sha256(command.encode()).hexdigest(),'exit_code':proc.returncode,
            'diagnostic_first_line':proc.stderr.splitlines()[0] if proc.stderr else '',
            'mode':'bash --noprofile --norc -n; parse only, no execution'}


def main():
    sources={}
    # Metadata-only eligibility remains current; no task or reference patch is opened.
    eligibility=load(CURRENT/'eligibility.json')
    assert next(r for r in eligibility['rows'] if r['task']=='werkzeug_2692')['eligible']
    for entry in eligibility['sources']:
        p=ROOT/entry['path'].replace('\\','/')
        assert sha(p)==entry['current_sha256']
    a,ac,am=attempt(CURRENT,'4-werkzeug_2692-control')
    b,bc,bm=attempt(CURRENT,'3-werkzeug_2692-candidate')
    pa,pac,pam=attempt(PRIOR,'4-werkzeug_2692-control')
    pb,pbc,pbm=attempt(PRIOR,'3-werkzeug_2692-candidate')
    for base,names in [(CURRENT,['4-werkzeug_2692-control','3-werkzeug_2692-candidate']),
                       (PRIOR,['4-werkzeug_2692-control','3-werkzeug_2692-candidate'])]:
        inventory=load(base/'evidence-hashes.json')
        for name in names:
            for relative in [f'local-screen/{name}/episode/trace.json',f'local-screen/{name}/episode/agent.patch',
                             f'local-screen/{name}/episode/result.json',f'local-screen/{name}-transport/calls.jsonl']:
                p=base/relative
                assert sha(p)==inventory[relative]
                sources[p.relative_to(ROOT).as_posix()]=sha(p)
    old_string=ac[20]['args']['old_string']
    original_body=ac[7]['observation']['content']
    exact_return='return result_type(scheme, netloc, url, query, fragment)'
    edit_request=next(r for r in am if any(t['function']['name']=='edit_file' for c in r['response']['choices'] for t in c['message'].get('tool_calls',[])))
    final_write_request=next(r for r in bm if any('writelines' in t['function'].get('arguments','') for c in r['response']['choices'] for t in c['message'].get('tool_calls',[])))
    grounding={'control_correct_files_identified_at_call':2,'control_actual_url_parse_body_read_at_call':8,
               'control_first_edit_attempt_call':21,'control_failed_old_string_matches_in_previous_body':original_body.count(old_string),
               'control_fabricated_return_name_seen_in_prior_tool_results':any('_url_parse(' in json.dumps(c['observation']) for c in ac[:20]),
               'control_real_return_present_in_tool_messages_at_first_edit':any(exact_return in str(m.get('content','')) for m in edit_request['request']['messages'] if m['role']=='tool'),
               'control_compaction_before_first_edit_physical_request':18,
               'control_post_failed_edit_reads_or_searches':list(range(22,29)),
               'control_fallback_write_call':29,'control_fallback_rejected':ac[28]['observation']['error_type']=='BudgetExceeded',
               'candidate_lookup_call':4,'candidate_full_bodies_returned_earlier_than_control':True,
               'candidate_failed_rewrite_call':28,'candidate_successful_rewrite_call':29,
               'candidate_successful_rewrite_charged_action':28,
               'candidate_real_return_present_in_tool_messages_before_successful_write':any(exact_return in str(m.get('content','')) for m in final_write_request['request']['messages'] if m['role']=='tool'),
               'candidate_post_lookup_read_file_calls':sum(c['name']=='read_file' for c in bc[4:28]),
               'candidate_successful_in_agent_validation_after_write':False,
               'candidate_post_write_diff_rejected':bc[29]['observation']['error_type']=='BudgetExceeded'}
    syntax={'control_denied_final_script':parse_only(ac[28]['args']['command']),
            'candidate_failed_script':parse_only(bc[27]['args']['command']),
            'candidate_successful_script':parse_only(bc[28]['args']['command'])}
    assert syntax['control_denied_final_script']['exit_code']==2
    assert syntax['candidate_successful_script']['exit_code']==0
    assert grounding['control_failed_old_string_matches_in_previous_body']==0
    assert not grounding['control_real_return_present_in_tool_messages_at_first_edit']
    assert grounding['candidate_real_return_present_in_tool_messages_before_successful_write']
    ratios={k:b[k]/a[k] for k in ['agent_seconds','physical_requests','input_tokens','output_tokens']}
    patch=(CURRENT/'local-screen/3-werkzeug_2692-candidate/episode/agent.patch').read_text()
    patch_review={'source_files':re.findall(r'^diff --git a/(\S+) b/\S+',patch,re.M),
                  'removed_catch_warnings_lines':len(re.findall(r'^-\s+with warnings\.catch_warnings\(\):',patch,re.M)),
                  'hunks':sum(s.startswith('@@') for s in patch.splitlines()),
                  'tests_touched':any('/tests/' in s or '/test_' in s for s in re.findall(r'^diff --git.*$',patch,re.M)),
                  'scope':'Broad removal across both source files, with indentation normalization in multiline calls; grade PASS does not prove a minimal patch or broader compatibility.'}
    result={'at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Existing exposed Werkzeug traces only; no new inference, task attempt, hidden-test inspection or replay execution.',
            'current_control':a,'current_candidate':b,'prior_local_control':pa,'prior_inactive_locator_candidate':pb,
            'source_grounding':grounding,'static_syntax_checks':syntax,'candidate_over_control_ratios':ratios,'candidate_patch_review':patch_review,
            'verdict':'REAL_SINGLE_TASK_WIN_WITH_WEAK_CAUSAL_ATTRIBUTION; retain PARK/no-repeat decision',
            'alternative_explanation':'Both agents located the cause early. The candidate spent one fewer charged action on retrieval and got a working structural rewrite on its final action; the control used a fabricated exact-match replacement and exhausted recovery calls. Locator, downstream sampling and edit strategy remain confounded.',
            'mechanism_refutation':'No evidence here for fewer read_file calls, fewer compactions, lower total tokens, faster completion, or earlier successful mutation on Werkzeug.',
            'next_step':{'immediate':'CPU-only measurement/fixture work: detect writelines and distinguish observed source from compaction summaries; construct a small synthetic post-compaction edit-recovery fixture with apostrophes/newlines and an intentional old-string mismatch.',
                         'acceptance':'The synthetic diagnostic must require a nonempty source-grounded edit and one successful verification within eight model requests; preserve missing edits, quoting failures and budget denials.',
                         'followup_if_cpu_ready':'A separately scoped few-minute local synthetic tool-use comparison focused on editing reliability; no selective real-Werkzeug rerun, panel repeat or paid backend escalation is earned by this audit.',
                         'do_not_do':'Do not buy more tool calls merely to execute the already malformed fallback; do not tune the candidate to the Werkzeug answer or claim leaderboard lift.'},
            'resource_use':{'new_model_requests':0,'new_gpu_seconds':0,'api_usd':0,'vertex_usd':0,'verification_reruns':0,'shell_parse_checks':3}}
    save('audit.json',result)
    save('source-hashes.json',sources)
    report=f'''Werkzeug trace audit — October 22, 2026

Finding: the control failed to execute a valid source edit. The candidate's
grader win is real, but one exposed-task win does not establish locator lift.
The existing PARK/no-repeat decision remains correct.

What happened to the control
1. Call 2 found both relevant files; call 8 read the actual url_parse body.
2. A compaction at physical request 18 removed that earlier literal source from
   the active tool-message context. The summary retained the proposed repair.
3. Call 21 tried an exact replacement containing a nonexistent _url_parse call.
   That old_string has ZERO matches in the previously returned source; the tool
   correctly rejected it. The first edit request no longer contained the real
   function return in its tool messages. This establishes the sequence, not a
   controlled proof that compaction caused the fabrication.
4. Calls 22–28 were more reads/searches. The final write at call 29 was rejected
   after 28 counted actions. The submitted patch was empty.
5. Existing grader receipt: 1 failed / 71 passed, normal exit 1, no collection,
   transport or infrastructure failure. Agent time: {a['agent_seconds']:.2f} s.

Giving that exact fallback another call would not fix this failure: bash -n
rejects its quoting with exit 2. This was a static CPU syntax check, not script
execution, a repository replay, or a regrade. No hidden assertions were opened.

What the candidate did differently
The locator returned complete relevant bodies at trace call 4. The candidate
then made 18 read_file calls and compacted twice. Its call-28 rewrite failed
shell parsing; call 29 (counted action 28) successfully removed catch_warnings
blocks using a line-based Python writelines transformation. The last attempt
had exact source recently re-read in context. No action remained for its git
diff or an agent-side verification. The independent grader passed all 72 tests.
Patch: {len(patch_review['source_files'])} source files, {patch_review['removed_catch_warnings_lines']} removed catch_warnings blocks,
{patch_review['hunks']} hunks; no test edits. It is broad, not a demonstrated minimal repair.

Comparison on this pair                         Control       Candidate
read_file calls                                {a['read_file_calls']:7}         {b['read_file_calls']:7}
grep search calls                              {a['grep_search_calls']:7}         {b['grep_search_calls']:7}
compactions                                    {len(a['compactions']):7}         {len(b['compactions']):7}
physical model requests                        {a['physical_requests']:7}         {b['physical_requests']:7}
input tokens                                   {a['input_tokens']:7}         {b['input_tokens']:7}
output tokens                                  {a['output_tokens']:7}         {b['output_tokens']:7}
agent seconds                                  {a['agent_seconds']:7.2f}         {b['agent_seconds']:7.2f}
resolved                                             no             yes

The locator replaced four grep calls with installation/lookup and one extra
read, leaving one more counted action for editing. That is a plausible small
contribution. It did not demonstrate less reading, delayed compaction, faster
completion or reduced token use on Werkzeug. The successful edit strategy also
changed, and no repeat was earned. The evidence cannot separate locator effect
from downstream sampling and a last-action rewrite that happened to execute.

Earlier local counterexamples
The earlier exact comparator also failed: a late partial wsgi edit, followed by
a malformed batch rewrite, left 1 failed / 71 passed. The earlier locator bundle
did not activate and made no source patch; it also failed 1/72. These are repeat
observations of ONE exposed task, not independent task wins. A historically
solved label does not make this local control reliably solved. No new grading
or comparison with protected/hidden material was performed.

Meaning and cheapest useful next step
Keep the activation fix as a working capability; keep the performance candidate
parked. The immediate failure mode is source-grounded edit execution after long
reading/compaction, not inability to find the files or lack of eight-minute time.

Spend zero GPU next: fix the offline first-edit detector's writelines blind spot
and prepare a tiny synthetic edit-recovery fixture covering retained source,
compacted source, apostrophes/newlines, and a rejected old-string match. Check
the fixture and editing path on CPU. A later short local synthetic comparison
should require a real edit AND one successful check within eight model requests.
That is a new mechanism diagnostic, not a selective repeat of the winning task.
Do not repeat the repository panel or escalate to Vertex from this result.
This audit did not edit candidate bundles or implement that proposed experiment.

Evidence and accounting
audit.json contains event indices, grounding checks, unchanged source verdicts,
compaction records, syntax-check hashes, patch scope and alternative explanations.
source-hashes.json binds 16 original trace/transport/patch/result files; their
hashes were checked against the original completed-run manifests.
Added model requests 0; GPU 0; API $0; Vertex $0. Only three CPU shell parse checks.
The butler found a broken pen, not a missing library.
'''
    with (OUT/'READOUT_2026-10-22.txt').open('x',encoding='utf-8') as f:f.write(report)
    save('evidence-hashes.json',{p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-hashes.json'})
    status=ROOT/'STATUS.md';s=status.read_text(encoding='utf-8')
    line=f'**2026-10-22 {datetime.now():%H:%M} MDT (Codex) — CLOSED: [Werkzeug trace audit](eval/dev-loop/20261022-1600-werkzeug-trace-audit/READOUT_2026-10-22.txt).** Control: fabricated edit match, recovery reads, empty patch; denied fallback also fails shell parsing. Candidate win valid but weakly attributable; PARK retained. No inference/Vertex use.\n\n'
    assert '20261022-1600-werkzeug-trace-audit' not in s
    status.write_text(s.replace('## Lanes\n\n','## Lanes\n\n'+line,1),encoding='utf-8',newline='\n')
    print(json.dumps({'finding':result['verdict'],'grounding':grounding,'syntax':syntax,'ratios':ratios,'source_files_verified':len(sources)},indent=2))


if __name__=='__main__':
    main()
