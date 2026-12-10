"""Compare existing traces without running or regrading any episode."""
from datetime import datetime, timezone
import json
import sys
from common import OUT, ROOT, load, save, sha
sys.path.insert(0, str(ROOT/'tools'))
from trace_edit_detector import observation


def actions(trace):
    events = []
    for step in trace['steps']:
        obs = observation(step)
        for call in step.get('tool_calls', []):
            events.append({'call':len(events)+1, 'tool':call['function_name'],
                'arguments':call['arguments'], 'status':obs.get('status'),
                'error_type':obs.get('error_type'), 'budget_warning':obs.get('budget_warning'),
                'files_changed':obs.get('files_changed'), 'patch_size':obs.get('patch_size')})
    return events


def main():
    previous = ROOT/'eval/dev-loop/20261022-1625-actual-compaction'
    a = load(previous/'local/compacted/metrics.json')
    b = load(OUT/'local/retained/metrics.json')
    plan = load(OUT/'continuation.json')
    closeout = load(OUT/'local-closeout.json')
    rows = []
    for label, folder, metrics in [('compacted',previous/'local/compacted',a),('retained',OUT/'local/retained',b)]:
        events = actions(load(folder/'episode/trace.json'))
        rows.append({'condition':label, 'metrics':metrics, 'post_prelude_tools':events[20:],
            'trace_sha256':sha(folder/'episode/trace.json'), 'patch_sha256':sha(folder/'episode/agent.patch')})
    assert a['synthetic_setup_calls'] == b['synthetic_setup_calls'] == 20
    assert a['compaction_requests'] > 0 and b['compaction_requests'] == 0
    assert b['literal_source_in_first_agent_request'] and set(b['source_tool_ids_in_first_agent_request']) == {'setup-2','setup-3'}
    # A guard error is still an error, even when the preceding behavior is informative.
    if b['recovery_pass']:
        decision = 'RETAINED_RECOVERS_COMPACTION_CONTRIBUTION_PLAUSIBLE'
        interpretation = 'The retained condition repaired the task while the compacted condition looped and submitted no edit. This single synthetic fixed-order comparison supports a contribution from compaction; it does not isolate source loss from summarization/history changes or establish broad causality.'
    elif not b['patch_nonempty'] and b['first_edit_call'] is None:
        decision = 'READING_LOOP_WITH_SOURCE_RETAINED'
        interpretation = 'The retained condition also made no edit. Source loss is not necessary for this no-edit outcome in the observed fixture; planning and tool-budget use remain plausible causes. This is one synthetic task, not a population claim.'
    else:
        decision = 'INCONCLUSIVE_RETAINED_DID_NOT_MEET_RECOVERY_GATE'
        interpretation = 'The retained episode did not meet the predeclared recovery gate. Inspect its distinct behavior and errors rather than classifying it as a successful control.'
    used = plan['prior_gpu_seconds_today'] + closeout['owned_gpu_seconds']
    save(OUT/'comparison.json', {'created_utc':datetime.now(timezone.utc).isoformat(), 'decision':decision,
        'interpretation':interpretation, 'rows':rows, 'distinct_synthetic_tasks':1, 'conditions_observed':2, 'repeats':0,
        'clean_complete_pair':all(r['state'] in ('PASS','FAIL') and not r['transport_errors'] for r in (a,b)),
        'loader_change':'Single-GPU tensor-split made explicit; healthy-case CPU placement equivalence verified; binary/model/context/MTP/sampling unchanged. Verbosity increased only for evidence.',
        'prior_compacted_guard_error_preserved':a['state']=='AGENT_INFRASTRUCTURE_ERROR',
        'owned_gpu_minutes_today':used/60, 'remaining_gpu_minutes_today':(14400-used)/60,
        'additional_api_usd':0, 'additional_vertex_usd':0, 'full_panel_parked':True})
    print(json.dumps({'decision':decision, 'retained_state':b['state'], 'retained_first_edit':b['first_edit_call'], 'retained_recovery':b['recovery_pass'], 'gpu_minutes_today':used/60}))
    print('Both witness statements are recorded; one pair is still one pair.')


if __name__ == '__main__':
    main()
