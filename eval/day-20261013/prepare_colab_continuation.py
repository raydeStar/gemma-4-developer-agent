"""Prepare a separately identified completion segment from saved metadata only."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
prior = HERE / 'colab-attempt2-priority-v12'
plan = json.loads((HERE / 'colab-plan-v3.json').read_text())
expected = plan['config']['tasks']
bundles = plan['config']['bundles']
rows = []
started = set()
for path in sorted(prior.glob('groups/*/summary.json')):
    summary = json.loads(path.read_text())
    started.update(summary['config']['tasks'])
    rows.extend(summary['runs'])
observed = {(row['task'], row['bundle']) for row in rows}
assert len(observed) == len(rows) == 76
assert not any(row.get('exception') or row.get('skipped') for row in rows)
pending = [task for task in expected if not all((task, bundle) in observed for bundle in bundles)]
assert len(pending) == 16
assert all((task, bundle) not in observed for task in pending for bundle in bundles)
interrupted = [task for task in pending if task in started]
assert interrupted == ['sqlfluff_2573']
source_path = HERE / 'prepare_colab_v3.py'
source = source_path.read_text()
replacements = [
    ('colab-dataset-v3', 'colab-dataset-v4'),
    ('locate-guard-heldout-20261013-attempt2', 'locate-guard-heldout-20261013-attempt2-continuation'),
    ('"tasks": frozen["tasks"]', '"tasks": ' + repr(pending)),
    ('"max_bench_minutes": 120', '"max_bench_minutes": 180'),
    ('150', '240'), ('140', '230'),
    ('at most 20 compute units', 'at most 30 additional compute units'),
    ('<=20 units', '<=30 additional units'),
    ('<=20 CU', '<=30 additional CU'),
    ('at most 20 compute units after live rate check', 'at most 30 additional compute units after live rate check'),
    ('54 declared tasks', '16 remaining declared tasks'),
    ('54 tasks; one attempt', '16 remaining tasks; one completion segment'),
    ('full 108-row schedule', 'remaining 32-row schedule'),
    ('colab-config-v3', 'colab-config-v4'),
    ('colab-boot-v3', 'colab-boot-v4'),
    ('gemma_day_20261013_v3', 'gemma_day_20261013_v4'),
    ('colab-plan-v3', 'colab-plan-v4'),
    ('plus the first attempt 0.70 CU stays <=30 additional CU', 'within <=30 additional CU at the verified rate'),
]
for old, new in replacements:
    source = source.replace(old, new)
ast.parse(source)
generated = HERE / 'prepare_colab_v4_generated.py'
with generated.open('x', encoding='utf-8') as stream:
    stream.write(source)
namespace = {'__name__': 'colab_continuation_generator', '__file__': str(generated)}
exec(compile(source, str(generated), 'exec'), namespace)
namespace['main']()
launch = HERE / 'colab-dataset-v4/launch.py'
text = launch.read_text()
assert 'time.sleep(240 * 60)' in text and '230 * 60' in text
assert '140 * 60' not in text and '150 * 60' not in text
receipt = {'source_version': 12, 'completed_pairs_preserved': 38, 'completed_rows_preserved': 76,
           'completion_tasks': pending, 'unstarted_tasks': [task for task in pending if task not in interrupted],
           'interrupted_pair_replacement': interrupted, 'replacement_requires_explicit_decision': True,
           'original_outcome': '140-minute allocation guard terminated process group; incomplete evidence preserved',
           'bundle_changes': False, 'evaluator_changes': False, 'stall_watchdog': True,
           'max_additional_cu': 30, 'soft_minutes': 230, 'hard_minutes': 240,
           'bench_minutes': 180, 'source_preparer_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(),
           'launch_sha256': hashlib.sha256(launch.read_bytes()).hexdigest(),
           'metadata_sha256': {str(path.relative_to(prior)): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in prior.rglob('*.json') if path.name != 'remote-files.json'}}
with (HERE / 'colab-completion-proposal.json').open('x') as stream:
    json.dump(receipt, stream, indent=2)
print(json.dumps({key: receipt[key] for key in ('completed_pairs_preserved', 'interrupted_pair_replacement',
                                              'max_additional_cu', 'launch_sha256')}))
