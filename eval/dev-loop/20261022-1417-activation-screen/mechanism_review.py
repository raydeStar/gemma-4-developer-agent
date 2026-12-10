"""Append a trace-based mechanism audit without changing frozen metrics or gates."""
import copy
import hashlib
import json
from pathlib import Path
import re
from prepare import OUT, sha
from readout import SCHEDULE, gate


def main():
    result = json.loads((OUT/'local-screen/readout.json').read_text())
    rows, corrected = [], copy.deepcopy(result['rows'])
    for index, (task, arm) in enumerate(SCHEDULE):
        folder = OUT/'local-screen'/f'{index+1}-{task}-{arm}'/'episode'
        if not (folder/'trace.json').exists():
            continue
        original = next(r for r in result['rows'] if r['task']==task and r['arm']==arm)
        trace = json.loads((folder/'trace.json').read_text())
        calls = []
        for step in trace['steps']:
            obs = step.get('observation',{}).get('content',{})
            if isinstance(obs,str):
                try: obs = json.loads(obs)
                except ValueError: obs = {'text':obs}
            if not isinstance(obs,dict): obs = {}
            for call in step.get('tool_calls',[]):
                calls.append((call,obs))
        first_write = original.get('first_edit_call')
        correction = None
        for number, (call,obs) in enumerate(calls,1):
            command = call.get('arguments',{}).get('command','')
            # The frozen detector includes .write(), but misses .writelines().
            if call.get('function_name')=='run_command' and re.search(r'\.writelines\s*\(',command) and obs.get('status')=='ok' and obs.get('exit_code',0)==0:
                if first_write is None or number<first_write:
                    first_write=number
                    correction={'reason':'Successful Python writelines source mutation missed by the frozen regex', 'call':number,
                                'command_sha256':hashlib.sha256(command.encode()).hexdigest()}
        lookup_events=[]
        actual_body_call=None
        body_files=set()
        for number,(call,obs) in enumerate(calls,1):
            command=call.get('arguments',{}).get('command','')
            if call.get('function_name')=='run_command' and '/tmp/locate.py' in command:
                output=obs.get('stdout','')
                headers=list(re.finditer(r'^([^\s]+\.py)\s+L\d+-\d+\s+(?:def|class)\s+[^\n]*\n',output,re.M))
                paths={h[1] for h in headers}
                complete_paths=set()
                for pos,header in enumerate(headers):
                    block=output[header.end():headers[pos+1].start() if pos+1<len(headers) else len(output)]
                    if not block.startswith('RANGE_ONLY:') and re.search(r'^\s*(?:(?:async\s+)?def\s+\w+\s*\(|class\s+\w+\s*[:(])',block,re.M):
                        complete_paths.add(header[1])
                complete=bool(complete_paths)
                if complete and obs.get('status')=='ok':
                    body_files.update(complete_paths)
                    actual_body_call=actual_body_call or number
                lookup_events.append({'call':number,'status':obs.get('status'),'contains_complete_body':complete,
                                      'returned_python_paths':sorted(paths),'complete_body_paths':sorted(complete_paths),'output_characters':len(output)})
        patch=(folder/'agent.patch').read_text()
        edited=set(re.findall(r'^diff --git a/(\S+) b/\S+',patch,re.M))
        location=actual_body_call
        corrected_mechanism=bool(location and first_write and location<first_write)
        early_names=[c.get('function_name') for c,o in calls[:4]]
        row={'task':task,'arm':arm,'grade':original['state'],'first_four_tools':early_names,
             'startup_at_calls_1_to_3':early_names[:3]==['load_skill','run_skill_script','run_command'],
             'lookup_events':lookup_events,'first_edit_frozen_metric':original.get('first_edit_call'),
             'first_edit_trace_review':first_write,'metric_correction':correction,
             'locator_before_edit_trace_review':corrected_mechanism,'edited_source_paths':sorted(edited),
             'locator_paths_overlapping_patch':sorted(body_files & edited),
             'read_file_calls_after_lookup_before_edit':sum(c.get('function_name')=='read_file' for n,(c,o) in enumerate(calls,1) if location and first_write and location<n<first_write),
             'skill_metadata_loads':sum(c.get('function_name')=='load_skill' for c,o in calls),
             'agent_error':original.get('agent_error'),'trace_sha256':sha(folder/'trace.json'),'patch_sha256':sha(folder/'agent.patch')}
        rows.append(row)
        target=next(r for r in corrected if r['task']==task and r['arm']==arm)
        target.update(first_edit_call=first_write,locator_call=actual_body_call,locator_before_edit=corrected_mechanism)
    report={'rows':rows,'original_gate_unchanged':result['gate'],'gate_with_writelines_detection':gate(corrected),
            'frozen_readout_or_execution_changed':False,
            'budget_note':'Trace call indices include skill metadata loading and submission. The preserved official harness charges installation and lookup against its configured 28-action budget; metadata loads are additional model/tool exchanges, retained in physical-request totals.',
            'interpretation':'Activation and useful localization are separate. A lookup before an eventual patch does not by itself establish causal solve lift. This audit does not relax any gate or trigger inference.'}
    with (OUT/'mechanism-review.json').open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({'reviewed':len(rows),'metric_corrections':sum(bool(r['metric_correction']) for r in rows),
                      'original_repeat_gate':result['gate']['pass'],'reviewed_repeat_gate':report['gate_with_writelines_detection']['pass']}))


if __name__=='__main__':
    main()
