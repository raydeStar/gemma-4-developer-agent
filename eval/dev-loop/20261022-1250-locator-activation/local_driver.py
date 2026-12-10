"""Four frozen synthetic episodes only; no repository panel or inference retry."""
import json
import os
from pathlib import Path
import sys
import time
from local_stage import launch
from readout import metrics
from strict_proxy import Proxy
from prepare_activation import OUT, ROOT, members, save, sha


def activation(episode):
    trace = json.loads((episode / 'trace.json').read_text())
    calls = []
    for step in trace['steps']:
        obs = step.get('observation', {}).get('content', {})
        if isinstance(obs, str):
            try: obs = json.loads(obs)
            except ValueError: obs = {'text': obs}
        for call in step.get('tool_calls', []):
            calls.append({'name': call['function_name'], 'args': call['arguments'], 'observation': obs})
    first = calls[:3]
    sequence = [c['name'] for c in first] == ['load_skill', 'run_skill_script', 'run_command']
    if sequence:
        sequence = first[0]['args'].get('skill_name') == 'g4-locate' and first[1]['args'] == {'skill_name': 'g4-locate', 'file_path': 'scripts/install.py'} and '/tmp/locate.py' in first[2]['args'].get('command', '')
    return {'first_three': first, 'startup_sequence': bool(sequence), 'locator_install_success': bool(sequence and 'INSTALLED /tmp/locate.py' in json.dumps(first[1]['observation']))}


def main():
    upstream = os.environ.pop('BODY_AGENT_LOCAL_URL') + '/chat/completions'
    key = os.environ.pop('BODY_AGENT_LOCAL_KEY')
    plan = json.loads((OUT / 'plan.json').read_text())
    runtime = json.loads((OUT / 'local-runtime.json').read_text())
    deadline = runtime['stop_at_epoch'] - 60
    observation = json.loads((OUT / 'local-serving-observation.json').read_text())
    prior = json.loads((ROOT / 'eval/dev-loop/20261022-1102-body-relaunch/local-serving-observation.json').read_text())
    assert observation['props']['default_generation_settings'] == prior['props']['default_generation_settings']
    rows = []
    for index, (fixture, arm) in enumerate(plan['schedule']):
        assert time.time() + 8 * 60 < deadline, 'Insufficient reserve for a complete synthetic episode'
        for name, digest in json.loads((OUT / 'code-freeze.json').read_text()).items():
            assert sha(OUT / name) == digest, name
        for bundle_arm in ['old', 'new']:
            assert members(ROOT / plan[bundle_arm + '_bundle']) == plan[bundle_arm + '_members']
        assert members(ROOT / 'submissions/ext-budgetaware-v2') == plan['unchanged_baseline']
        fixture_plan = next(f for f in plan['fixtures'] if f['name'] == fixture)
        assert members(OUT / fixture) == fixture_plan['files']
        folder = OUT / 'local-synthetic' / f'{index+1}-{fixture}-{arm}'
        transport = folder.parent / (folder.name + '-transport')
        proxy = Proxy(upstream, key, 'local', transport, 0, 8, min(deadline, time.time() + 540))
        spec = {'task': json.loads((OUT / fixture / 'task.json').read_text()), 'arm': arm, 'out': str(folder / 'episode'),
                'base_url': proxy.start(), 'tasks_path': str(OUT / fixture / 'task.json'), 'snapshot': str(OUT / fixture / 'toy.tgz'),
                'bundle': str(ROOT / plan[arm + '_bundle']), 'max_model_requests': 8,
                'sandbox_root': '/tmp/locator-activation-20261022/' + folder.name}
        try:
            exitcode = launch(spec, sys.executable, folder, deadline)
        finally:
            proxy.close()
        if not (folder / 'episode/result.json').exists():
            rows.append({'fixture': fixture, 'arm': arm, 'state': 'PROCESS_ERROR', 'exitcode': exitcode})
            break
        result = metrics(folder / 'episode', transport)
        result.update(activation(folder / 'episode'), fixture=fixture, exitcode=exitcode, transport_failure=proxy.gate.failed)
        result['activation_pass'] = bool(result['state'] == 'PASS' and result['startup_sequence'] and result['locator_install_success'] and result['locator_before_edit'] and not result['transport_errors'] and not result['protocol_errors'])
        save(folder / 'metrics.json', result)
        rows.append(result)
        (OUT / 'progress.json').write_text(json.dumps(rows, indent=2))
        print(json.dumps({k: result[k] for k in ['fixture','arm','state','activation_pass','physical_model_calls','output_tokens','first_edit_call']}), flush=True)
        if result['state'] not in ('PASS', 'FAIL') or result['transport_errors'] or result['transport_failure']:
            break
    new = [r for r in rows if r['arm'] == 'new']
    passed = len(rows) == 4 and len(new) == 2 and all(r['activation_pass'] for r in new)
    save(OUT / 'synthetic-readout.json', {'rows': rows, 'activation_proven_on_synthetic': passed, 'repository_attempts': 0,
        'automatic_panel_launch': False, 'decision': 'SYNTHETIC_ACTIVATION_READY' if passed else 'ACTIVATION_NOT_PROVEN'})
    print('Synthetic diagnostic complete. A small denominator still wears a small hat.', flush=True)


if __name__ == '__main__':
    main()
