"""Prepare the already requested exact-engine repeat-guard development screen."""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
from prepare_completion import replace_monitor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DAY = HERE.parent / 'day-20261013'
LABEL = 'repeatguard-evening-20261013'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    decision_path = HERE / 'deploy-decision/decision.json'
    decision = json.loads(decision_path.read_text())
    evening = json.loads((HERE / 'evening-plan.json').read_text())
    original = json.loads((DAY / 'd-12b/plan.json').read_text())
    model = decision['repeatguard_model']
    baseline = 'v12b-editguard' if '-12b-' in model else 'v4-editguard'
    bundles = [baseline, 'v4-repeatguard']
    selected = [ROOT / 'submissions' / name for name in bundles]
    # The frozen rule is the only prompt delta; model and all other bytes match.
    rule = evening['repeatguard']['rule']
    for name in original['derivation']:
        left, right = [(folder / name).read_bytes() for folder in selected]
        if name == 'prompts/system.md':
            assert right == left.rstrip() + b'\n\n' + rule.encode() + b'\n'
        else:
            assert right == left, name
    args.output.mkdir(exist_ok=False)
    stage = args.output / 'dataset'; stage.mkdir()
    for name in ('bench_main_gemma.py', 'bench_heldout.py', 'bench_entry_gemma.py', 'kaggle_image_overrides.txt', 'dataset-metadata.json'):
        shutil.copy2(DAY / 'd-12b/dataset' / name, stage / name)
    for bundle in selected:
        for name in original['derivation']:
            shutil.copy2(bundle / name, stage / (bundle.name + '__' + name.replace('/', '-SLASH-')))
    config = dict(original['config'], tasks=evening['repeatguard']['screen_tasks'], bundles=bundles,
                  model_handle='google/gemma-4/other/' + model + '/2', max_bench_minutes=60,
                  note='Owner evening step 3: one 12-task/four-repository paired repeatguard development screen. Both arms contemporaneous. No automatic retry, upload or promotion.')
    (stage / 'bench_config.json').write_text(json.dumps(config, indent=2), newline='\n')
    members = {p.name: sha(p) for p in stage.iterdir() if p.name != 'dataset-metadata.json'}
    launch = (DAY / 'd-12b/dataset/launch.py').read_text()
    assert sha(DAY / 'd-12b/dataset/launch.py') == original['launch_sha256']
    loop = [n for n in ast.walk(ast.parse(launch)) if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'source'][0]
    prior_codes = ast.literal_eval(loop.iter)
    codes = [s.replace(repr(original['config']), repr(config)).replace(repr(original['members']), repr(members))
              .replace('editguard-12b-heldout-20261013', LABEL)
              .replace('110*60', '99*60').replace('110min cell execution guard', '99min repeatguard execution guard') for s in prior_codes]
    codes = [replace_monitor(source) for source in codes]
    assert repr(config) in '\n'.join(codes) and repr(members) in '\n'.join(codes)
    launch = launch.replace(repr(prior_codes), repr(codes), 1).replace('editguard-12b-heldout-20261013', LABEL)
    launch = launch.replace('time.sleep(120*60)', 'time.sleep(103*60)')
    ast.parse(launch)
    (stage / 'launch.py').write_text(launch, encoding='utf-8')
    (args.output / 'boot.py').write_text((DAY / 'd-12b/boot.py').read_text().replace(original['launch_sha256'], sha(stage / 'launch.py')))
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'PREPARED_NOT_LAUNCHED',
            'authorization': 'Owner invoked evening command step 3: test on exact engine in completion session if capacity allows, otherwise next.',
            'config': config, 'label': LABEL, 'members': members, 'launch_sha256': sha(stage / 'launch.py'),
            'selection_readout': {'path': str(decision_path), 'sha256': sha(decision_path)},
            'predeclared_screen': {'path': str(HERE / 'evening-plan.json'), 'sha256': sha(HERE / 'evening-plan.json')},
            'screen_pairs': len(config['tasks']), 'screen_repositories': 4,
            'budget': {'max_rate_cu_h': 6.8, 'execution_minutes': 99, 'hard_cell_minutes': 103,
                       'allocation_reserve_minutes': 2, 'max_estimated_cu': 11.9,
                       'ceiling_cu': 12,
                       'basis': 'Before launch: observed 12B completion setup about 25 minutes, larger 31B download possible, and up to 48 task minutes for three non-SQL groups plus three single-task SQL groups. Replaces the unlaunched 8.5-CU draft budget; task/model settings and the frozen screen are unchanged.',
                       'scope': 'Step 3 repeatguard study, separate from the 10-unit step 1 completion ceiling.'},
            'automatic_retry': False, 'qualification': 'Exposed development screen, not fresh validation or promotion.'}
    (args.output / 'plan.json').write_text(json.dumps(plan, indent=2))
    (args.output / 'preflight.json').write_text(json.dumps({'state': 'OFFLINE_PREFLIGHT_PASSED', 'plan_sha256': sha(args.output / 'plan.json'),
        'model_calls': 0, 'basis': 'Both exact bundles CPU compiled; byte comparison proves one prompt rule is the sole arm difference.'}, indent=2))
    print(json.dumps({'state': plan['state'], 'pairs': plan['screen_pairs'], 'model': model, 'launch_sha256': plan['launch_sha256'], 'budget': plan['budget']}))


if __name__ == '__main__':
    main()
