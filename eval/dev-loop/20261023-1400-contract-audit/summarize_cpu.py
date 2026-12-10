"""Summarize frozen native checks without treating infrastructure as a verdict."""
from collections import Counter
from prepare_audit import OUT, load, save, sha

GOOD = {'RDT_977': 'b', 'cfn-lint_3965': 'a', 'docformatter_177': 'a',
        'flask_4575': 'a', 'jinja_1665': 'b', 'packaging_218': 'b',
        'packaging_73': 'a', 'pystac_607': 'a'}


def main():
    execution = load(OUT / 'execution-summary.json')
    frozen = load(OUT / 'execution-freeze.json')
    assert sha(OUT / 'selection-v2.json') == frozen['selection_sha256']
    assert sha(OUT / 'pytest_observer.py') == frozen['observer_sha256']
    assert sha(OUT / 'run_cpu_linux.py') == frozen['runner_sha256']
    rows, raw = [], {}
    for run in execution['runs']:
        task, suite, version = run['run_id'].split('--')
        path = OUT / 'results' / (run['run_id'] + '.json')
        item = load(path) if path.exists() else {}
        raw[run['run_id']] = item
        reports = item.get('reports', [])
        calls = [r for r in reports if r['phase'] == 'call']
        row = {**run, 'task': task, 'suite': suite, 'version': version,
               'pytest_exit': item.get('pytest_exit'),
               'call_outcomes': dict(Counter(r['outcome'] for r in calls)),
               'setup_teardown_failures': [r['node'] for r in reports if r['phase'] != 'call' and r['outcome'] == 'failed'],
               'collection_errors': item.get('collection_errors', []),
               'wrong_source_modules': item.get('wrong_source_modules', {}),
               'loaded_project_modules_count': len(item.get('loaded_project_modules', {})),
               'blocked_operations': item.get('blocked_operations', []),
               'changed_file_functions_called': sorted({f for v in item.get('observed_changed_functions', {}).values() for f in v}),
               'call_failures': [r for r in calls if r['outcome'] == 'failed']}
        rows.append(row)
    paired = []
    for task, suite in sorted({(r['task'], r['suite']) for r in rows}):
        good = GOOD[task]
        bad = 'b' if good == 'a' else 'a'
        versions = {v: raw[f'{task}--{suite}--{v}'] for v in ('base', good, bad)}
        outcomes = {v: {r['node']: r['outcome'] for r in item.get('reports', []) if r['phase'] == 'call'} for v, item in versions.items()}
        nodes = set().union(*(set(o) for o in outcomes.values()))
        separating = [n for n in nodes if outcomes[bad].get(n) == 'failed' and outcomes[good].get(n) == 'passed']
        good_regressions = [n for n in nodes if outcomes['base'].get(n) == 'passed' and outcomes[good].get(n) == 'failed']
        paired.append({'task': task, 'suite': suite, 'good': good, 'bad': bad,
                       'completed_call_nodes_by_version': {v: len(o) for v, o in outcomes.items()},
                       'bad_failed_good_passed_nodes': sorted(separating),
                       'separating_base_pass_nodes': sorted(n for n in separating if outcomes['base'].get(n) == 'passed'),
                       'separating_base_fail_nodes': sorted(n for n in separating if outcomes['base'].get(n) == 'failed'),
                       'good_new_failure_nodes': sorted(good_regressions),
                       'warning': 'Mechanical differences require manual adjudication; existing tests can encode old behavior, and call failures can be infrastructure.'})
    summary = {'runs': rows, 'paired': paired,
               'test_process_wall_seconds_sum': sum(r.get('wall_seconds', 0) for r in rows),
               'runner_wall_seconds': execution['total_wall_seconds'],
               'fixture_copy_wall_seconds': frozen['total_setup_seconds'],
               'selection_seconds': sum(r['selection_seconds'] for r in load(OUT / 'selection-v2.json')['records']),
               'public_preparation_seconds': load(OUT / 'public-manifest.json')['preparation_seconds'],
               'source_bindings_valid': all(r['loaded_project_modules_count'] > 0 and not r['wrong_source_modules'] for r in rows),
               'source_binding_note': 'Empty module inventory is unverified, not a pass. Six Jinja inventories use the wrong package key; changed-file call paths remain recorded.',
               'corrects': 'mechanical-summary.json treated an empty module inventory as valid; no behavior was rerun',
               'no_retries': True}
    save(OUT / 'mechanical-summary-v2.json', summary)
    for row in paired:
        print(row['task'], row['suite'], row['completed_call_nodes_by_version'],
              'separating=', len(row['bad_failed_good_passed_nodes']), 'good_new_failures=', len(row['good_new_failure_nodes']))
    print('Mechanical summary complete. A red light still needs a reason.')


if __name__ == '__main__':
    main()
