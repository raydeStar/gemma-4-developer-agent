"""Read and seal all four synthetic outcomes; no inference or regrading."""
from datetime import datetime, timezone
import json
import sys
from common import OUT, ROOT, load, save, sha, members
sys.path.insert(0,str(ROOT/'tools'))
from trace_edit_detector import observation


def trace_actions(folder):
    events=[]
    for step in load(folder/'episode/trace.json')['steps']:
        obs=observation(step)
        for call in step.get('tool_calls',[]):
            events.append({'call':len(events)+1,'tool':call['function_name'],'arguments':call['arguments'],
                'status':obs.get('status'),'error_type':obs.get('error_type'),
                'budget_warning':obs.get('budget_warning'),'patch_size':obs.get('patch_size'),
                'files_changed':obs.get('files_changed')})
    return events


def main():
    continuation=load(OUT/'continuation.json')
    plan=load(OUT/'plan.json')
    pair=load(OUT/'pair-readout.json')
    closeout=load(OUT/'local-closeout.json')
    assert pair['complete'] and pair['attempted']==2 and pair['stop'] is None
    assert closeout['state']=='FINISHED'
    paths=[
        ('initial','compacted',ROOT/'eval/dev-loop/20261022-1625-actual-compaction/local/compacted'),
        ('initial','retained',ROOT/'eval/dev-loop/20261022-1728-retained-loader-fix/local/retained'),
        ('repeat','compacted',OUT/'local/compacted'),
        ('repeat','retained',OUT/'local/retained')]
    rows=[]
    for trial,arm,folder in paths:
        metrics=load(folder/'metrics.json')
        transport=[json.loads(line) for line in (folder/'transport/calls.jsonl').read_text().splitlines()]
        actual=[r for r in transport if r.get('attempts')]
        assert len(actual)==metrics['physical_model_calls']<=12
        assert metrics['synthetic_setup_calls']==20
        assert all(isinstance(r.get('response',{}).get('usage',{}).get('completion_tokens'),int) for r in actual)
        assert metrics['agent_seconds']<480
        if arm=='retained':
            assert metrics['compaction_requests']==0 and metrics['literal_source_in_first_agent_request']
            assert set(metrics['source_tool_ids_in_first_agent_request'])=={'setup-2','setup-3'}
        else:
            assert metrics['compaction_requests']>0 and metrics['source_tool_ids_lost']
            assert not metrics['literal_source_in_first_agent_request']
        events=trace_actions(folder)
        rows.append({'trial':trial,'arm':arm,'metrics':metrics,'post_prelude_tools':events[20:],
            'trace_sha256':sha(folder/'episode/trace.json'),'patch_sha256':sha(folder/'episode/agent.patch'),
            'transport_sha256':sha(folder/'transport/calls.jsonl')})
    a,b=rows[2]['metrics'],rows[3]['metrics']
    assert a['state']=='FAIL' and b['state']=='PASS' and b['recovery_pass']
    assert all(not row['metrics']['transport_errors'] and not row['metrics']['protocol_errors'] for row in rows[2:])
    assert a['first_edit_call']==28 and b['first_edit_call']==22
    assert not a['failure_chain_reproduced'] and not b['failure_chain_reproduced']
    for rel,digest in load(OUT/'code-freeze.json').items(): assert sha(ROOT/rel)==digest,rel
    for name,record in load(OUT/'source-binding.json').items():
        assert sha(OUT/name)==record['sha256']==sha(ROOT/record['source']),name
    verified_prior=0
    for dirname in ['20261022-1625-actual-compaction','20261022-1728-retained-loader-fix','20261022-1802-synthetic-pair-repeat']:
        folder=ROOT/'eval/dev-loop'/dirname
        manifest=load(folder/'evidence-hashes.json')
        for rel,digest in manifest.items(): assert sha(folder/rel)==digest,rel
        verified_prior+=len(manifest)
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    old=ROOT/'eval/dev-loop/20261022-1728-retained-loader-fix'
    assert load(OUT/'local-runtime.json')['command']==load(old/'local-runtime.json')['command']
    assert load(OUT/'local-serving-observation.json')['props']['default_generation_settings']==load(old/'local-serving-observation.json')['props']['default_generation_settings']
    monitoring=[json.loads(line) for line in (OUT/'host-resource-events.jsonl').read_text().splitlines()]
    assert monitoring and all(r['status']=='ok' and r['unreal_active'] is False for r in monitoring)
    for arm in ('compacted','retained'): assert load(OUT/f'{arm}-admission.json')['unreal_active'] is False
    release=json.loads((OUT/'release-verification.json').read_text(encoding='utf-8-sig'))
    assert not release['owned_alive'] and not release['listeners']
    used=continuation['prior_gpu_seconds_today']+closeout['owned_gpu_seconds']
    initial=load(ROOT/'eval/dev-loop/20261022-1802-synthetic-pair-repeat/local-closeout.json')
    total_this_request=initial['owned_gpu_seconds']+closeout['owned_gpu_seconds']
    verdict={
        'created_utc':datetime.now(timezone.utc).isoformat(),
        'decision':'RETAINED_ADVANTAGE_REPEATED_ON_ONE_SYNTHETIC_TASK',
        'repeat_complete_clean_pair':True,'repeat_scheduled':2,'repeat_attempted':2,
        'repeat_pair_wins_for_retained':1,'repeat_pair_losses_for_retained':0,
        'retained_recovery_successes':2,'retained_attempts':2,
        'compacted_valid_failures':1,'compacted_infrastructure_outcomes':1,'compacted_attempts':2,
        'distinct_synthetic_tasks':1,'paired_trials':2,'fully_clean_pairs':1,
        'repeated_literal_no_edit_loop':False,'exact_werkzeug_failed_edit_chain_reproduced':False,
        'repeated_late_or_absent_edit_with_compaction':True,
        'repeated_early_exact_edit_with_retention':True,
        'causal_limit':'Compaction changes source availability, summary text, retained history and context length together. One fixed-order synthetic task and uncontrolled sampling do not isolate a universal cause or competition lift.',
        'rows':rows,'unreal_active_samples':0,'host_monitor_samples':len(monitoring),
        'owned_gpu_seconds_initial_host_failure':initial['owned_gpu_seconds'],
        'owned_gpu_seconds_completed_pair':closeout['owned_gpu_seconds'],
        'owned_gpu_seconds_this_request':total_this_request,
        'owned_gpu_minutes_today':used/60,'remaining_gpu_minutes_today':(14400-used)/60,
        'new_physical_model_calls':a['physical_model_calls']+b['physical_model_calls'],
        'new_output_tokens':a['output_tokens']+b['output_tokens'],
        'new_input_tokens':a['input_tokens']+b['input_tokens'],
        'additional_api_usd':0,'additional_vertex_usd':0,'cloud_allocations':0,
        'owned_processes_released':True,'full_panel_parked':True,
        'next_action':'CPU-only prototype of bounded exact-source preservation across actual compaction, followed only by a separately authorized synthetic comparison. Do not disable compaction globally or launch the full panel.'}
    save(OUT/'adjudication.json',verdict)
    report=f'''Frozen synthetic pair repeat — October 22, 2026

Decision: RETAINED ADVANTAGE REPEATED ON ONE SYNTHETIC TASK
The authorized repeat completed both conditions, each once, in original order:
compacted then retained. The compacted condition is a valid FAIL; the retained
condition is PASS with all six tests passing. Neither new arm has protocol,
transport, request-cap, collection or grading errors. No automatic repeat follows.

                  Initial compacted   Initial retained   Repeat compacted   Repeat retained
Harness state     INFRA_ERROR         PASS               FAIL               PASS
Tests pass/fail   1 / 5               6 / 0              2 / 4              6 / 0
First edit call   none                22                 28                 22
Real compactions  2                   0                  1                  0
Model requests    12                  7                  11                 9
Output tokens     9433                1524               3691               2384
Input tokens      99503               140606             92850              186481
Agent seconds     255.97              111.22             49.92              41.01

There is one distinct synthetic task, four model episodes, two paired trials,
and one fully clean pair. The initial compacted run's finalization error is not
converted into a valid failure or removed from the record. Retained recovery is
2/2; compacted results are one valid failure and one infrastructure outcome with
an independently failing empty patch. This is not four independent tasks.

What happened in this repeat
Both arms began from the frozen snapshot and executed the same 20 scripted real
read/search tools, charged against the 28-call budget. In compacted, actual ADK
compaction removed the early exact source from the first live request. The model
searched at 21, reread the function bodies at 22, then spent calls 23–27 finding
and rereading the helper, references and tests. It finally edited at 28 using a
Python line scanner. That scanner skipped blank lines after a function header
but did not skip its docstring. It therefore missed pack(), whose docstring
precedes the advisory context. Four wrappers were removed, one remained, and
four tests still failed. No verification call remained after the edit. The agent
submitted the partial patch and finalized cleanly. There was no rejected edit.

Retained still had the exact source at its first live request. It ran baseline
tests at 21, performed exact edits at 22 and 23, and passed tests at 24. It then
removed now-unused imports at 25 and 26, verified again at 27, and submitted.
Independent grading passed all six tests. Tests and unrelated diagnostic source
were unchanged. The final patch differs from the first retained patch by import
cleanup; no candidate or fixture was edited between trials.

Mechanism judgment
The solve advantage and early-edit pattern repeated. The literal no-edit loop
did not: the compacted repeat made a late, incomplete edit. The exact longer
Werkzeug chain of fabricated old_string, rejected edit and failed recovery was
not reproduced in either live pair. Keep these conclusions separate.
These traces support compaction-related reorientation and budget loss as a
contributor in this fixture. Exact source was available again by call 22 in the
compacted repeat, yet it kept inspecting, so source absence alone does not explain
the later choices. Disabling compaction also changes summaries, history length
and attention; no single mechanism is isolated. Retention used about twice as
many input tokens in the repeat. Permanent global compaction disable is not
justified by this small synthetic result.

Frozen execution and checks
The fixture, bundle, episode, proxy, grader, sampling and per-arm limits were
byte-identical to the originals. Compaction remained at 14336 tokens, retention 5,
interval 5 and overlap 2; the retained condition disabled it as originally frozen.
Each arm kept 12 physical requests including summaries, 28 charged tools, eight
minutes and concurrency one. No inference retries occurred. The repaired loader
used the same --tensor-split 1, logging, target/draft files, binaries, MTP, GPU
placement, context and generation defaults as the successful retained control.
Both ran in one healthy server session; cache warmth/order can affect timing.
Earlier timing also included Unreal overlap, so wall times are descriptive only.
Host monitoring recorded {len(monitoring)} clear samples; neither admission saw Unreal.

Preserved infrastructure error and explicit relaunch
The first server allocation in this request loaded successfully but my new
pre-arm host check attempted to invoke tasklist.exe inside a WSL session without
Windows-executable interoperability. It stopped before any model call or episode.
Its zero-attempt receipt and {initial['owned_gpu_seconds']:.2f} GPU seconds are preserved in
eval/dev-loop/20261022-1802-synthetic-pair-repeat/.
I moved Windows inventory to the Windows launcher and passed fresh state to WSL
through JSON. Eight dispatcher checks, six host-state checks and a real CPU-only
Windows-to-WSL bridge test passed. The owner then explicitly authorized one
relaunch; the authorization and both allocations are recorded. The repaired
episode code itself did not change. The new host guard, rather than a relaxed
condition or a hidden retry, enabled the completed pair.

Resources and release
Successful pair: {closeout['owned_gpu_seconds']:.2f} owned GPU seconds.
Including initial host-check failure: {total_this_request:.2f} seconds ({total_this_request/60:.2f} minutes) this request.
Today: {used/60:.2f}/240 GPU minutes; {(14400-used)/60:.2f} minutes remain.
New model requests: 20; output tokens: 6075; input tokens: 279331.
Additional API/Vertex/cloud spending: $0; no Kaggle/Colab use.
Owned Windows server, watchdog and WSL episode processes exited. Port 8022 has
no listener; host monitoring stopped and GPU memory returned to desktop levels.
The full panel, promotion, submissions and LoRA remain parked.

Next justified action / restart note
Keep this as development evidence. The cheapest next work is a CPU-only bounded
exact-source preservation prototype across actual compaction, then a separately
authorized synthetic comparison. No full-panel launch or blanket compaction
disable follows from this result. Both allocation markers are consumed; do not
rerun these launchers or overwrite their evidence. All receipts are local and
verified; no process needs to run overnight.

The signal repeated; the denominator did not magically grow a moustache.
'''
    (OUT/'READOUT_2026-10-22.txt').write_text(report,encoding='utf-8')
    manifest=members(OUT)
    save(OUT/'evidence-hashes.json',manifest)
    assert all(sha(OUT/rel)==digest for rel,digest in manifest.items())
    save(OUT/'final-verification.json',{'new_files_verified':len(manifest),'prior_evidence_files_verified':verified_prior,
        'frozen_code_valid':True,'fixture_and_bundles_unchanged':True,'serving_defaults_unchanged':True,
        'two_scheduled_episodes_completed':True,'unreal_absent_in_all_samples':True,
        'owned_processes_released':True,'manifest_sha256':sha(OUT/'evidence-hashes.json')})
    print(json.dumps({k:verdict[k] for k in ['decision','repeat_complete_clean_pair','new_physical_model_calls','owned_gpu_minutes_today','remaining_gpu_minutes_today','owned_processes_released']}))
    print('The repeated evidence is filed, and the GPU has been shown the door.')


if __name__=='__main__': main()
