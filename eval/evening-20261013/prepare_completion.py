"""Prepare one missing-task completion; preserve returned failures and the interrupted segment."""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
DAY = HERE.parent / 'day-20261013'
ROOT = HERE.parents[1]
LABEL = 'editguard-12b-evening-completion-20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_monitor(source):
    old = '''    rows = subprocess.run("grep -c 'resolved=' /content/bench.log", shell=True, capture_output=True, text=True).stdout.strip()
    print(time.strftime('%H:%M'), rows, 'task rows done', flush=True)'''
    if old not in source:
        return source
    new = '''    observed = {}
    for summary_path in [Path('/content/working/bench/summary.json'), *Path('/content/working/bench').glob('groups/*/summary.json')]:
        try:
            for row in json.loads(summary_path.read_text()).get('runs', []):
                observed[(row['task'], row['bundle'])] = row
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    rows = list(observed.values())
    print(time.strftime('%H:%M'), json.dumps({'returned':len(rows),'resolved':sum(r.get('resolved') is True for r in rows),'timeouts':sum('timeout' in str(r.get('error_message') or '').lower() for r in rows),'exceptions':sum(bool(r.get('exception')) for r in rows),'skipped':sum(bool(r.get('skipped')) for r in rows)}),flush=True)'''
    return source.replace(old, new)


def missing_tasks(readout, expected):
    rows = {row['task']: row for segment in readout['segments'] for row in segment['rows']}
    assert set(rows) <= set(expected)
    # An infrastructure ERROR needs its own adjudication, never a covert retry.
    assert not any(row['outcome'] == 'ERROR' for row in rows.values()), 'Infrastructure outcomes require review'
    return [task for task in expected if task not in rows or rows[task]['outcome'] == 'INCOMPLETE']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--readout', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--label', default=LABEL)
    parser.add_argument('--execution-minutes', type=int, default=82)
    parser.add_argument('--hard-cap-minutes', type=int, default=86)
    parser.add_argument('--cap-cu', type=float, default=10)
    parser.add_argument('--await-owner-extension', action='store_true')
    args = parser.parse_args()
    assert args.execution_minutes > 0 and args.hard_cap_minutes >= args.execution_minutes + 4
    estimated = 6.8 * (args.hard_cap_minutes + 2) / 60
    assert estimated <= args.cap_cu
    if (args.label != LABEL or args.cap_cu > 10 or args.execution_minutes != 82 or args.hard_cap_minutes != 86):
        assert args.await_owner_extension, 'A changed completion proposal must explicitly await its decision'
    note = ('PROPOSAL awaiting owner extension: one missing-task completion, up to ' + str(args.cap_cu) +
            ' additional CU. No launch authorization; preserve all prior outcomes and no automatic retry.'
            if args.await_owner_extension else
            'Owner evening command: one missing-task completion, <=10 additional CU. Original returned results preserved; no automatic retry.')
    prior = json.loads((DAY / 'd-12b/plan.json').read_text())
    report = json.loads(args.readout.read_text())
    pending = missing_tasks(report, prior['config']['tasks'])
    assert pending and len(pending) < 54
    assert not args.output.exists()
    args.output.mkdir()
    stage = args.output / 'dataset'
    shutil.copytree(DAY / 'd-12b/dataset', stage)
    old_config = prior['config']
    config = dict(old_config, tasks=pending, max_bench_minutes=args.execution_minutes - 4, note=note)
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2), newline='\n')
    launch = (stage / 'launch.py').read_text()
    assert sha(stage / 'launch.py') == prior['launch_sha256']
    loops = [node for node in ast.walk(ast.parse(launch)) if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and node.target.id == 'source']
    assert len(loops) == 1
    codes = ast.literal_eval(loops[0].iter)
    new_members = {name: sha(stage / name) for name in prior['members']}
    for index, source in enumerate(codes):
        source = source.replace(repr(old_config), repr(config))
        source = source.replace(repr(prior['members']), repr(new_members))
        source = source.replace('editguard-12b-heldout-20261013', args.label)
        source = source.replace('110*60', f'{args.execution_minutes}*60').replace('110min cell execution guard', f'{args.execution_minutes}min completion execution guard')
        codes[index] = replace_monitor(source)
    assert repr(config) in '\n'.join(codes)
    assert repr(new_members) in '\n'.join(codes)
    # Keep the proven setup/watchdog and replace only the bounded outer schedule.
    old_codes = ast.literal_eval(loops[0].iter)
    assert repr(old_codes) in launch
    launch = launch.replace(repr(old_codes), repr(codes), 1)
    launch = launch.replace('editguard-12b-heldout-20261013', args.label)
    launch = launch.replace('time.sleep(120*60)', f'time.sleep({args.hard_cap_minutes}*60)')
    launch = launch.replace('One D attempt.', 'One owner-authorized evening completion.')
    ast.parse(launch)
    assert f'time.sleep({args.hard_cap_minutes}*60)' in launch and f'{args.execution_minutes}*60' in launch
    (stage / 'launch.py').write_text(launch, encoding='utf-8')
    boot = (DAY / 'd-12b/boot.py').read_text().replace(prior['launch_sha256'], sha(stage / 'launch.py'))
    (args.output / 'boot.py').write_text(boot, encoding='utf-8')
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(),
            'state': 'PREPARED_AWAITING_OWNER_EXTENSION' if args.await_owner_extension else 'PREPARED_NOT_LAUNCHED',
            'authorization': {'path': 'CODEX_COMMAND_2026-10-13-evening.md', 'sha256': sha(ROOT / 'CODEX_COMMAND_2026-10-13-evening.md'),
                              'extension_required': args.await_owner_extension, 'extension_approved': False},
            'config': config, 'label': args.label, 'members': new_members, 'launch_sha256': sha(stage / 'launch.py'),
            'boot_sha256': sha(args.output / 'boot.py'), 'prior_readout': {'path': str(args.readout), 'sha256': sha(args.readout)},
            'completed_rows_preserved': report['paired']['completed_pairs'], 'only_missing_tasks': pending,
            'bundle_changes': False, 'evaluator_changes': False, 'automatic_retry': False,
            'budget': {'max_additional_cu': args.cap_cu, 'max_rate_cu_h': 6.8, 'execution_minutes': args.execution_minutes,
                       'hard_cell_minutes': args.hard_cap_minutes, 'allocation_reserve_minutes': 2,
                       'max_estimated_cu': estimated},
            'limitations': prior['limitations']}
    with (args.output / 'plan.json').open('x') as out:
        json.dump(plan, out, indent=2)
    (args.output / 'preflight.json').write_text(json.dumps({'state': 'OFFLINE_PREFLIGHT_PASSED',
        'plan_sha256': sha(args.output / 'plan.json'), 'basis': 'Same frozen candidate/evaluator, original CPU compile retained; changed schedule and caps only.',
        'model_calls': 0, 'launch_sha256': plan['launch_sha256']}, indent=2))
    print(json.dumps({'pending': pending, 'preserved': plan['completed_rows_preserved'], 'launch_sha256': plan['launch_sha256'], 'budget': plan['budget']}))


if __name__ == '__main__':
    main()
