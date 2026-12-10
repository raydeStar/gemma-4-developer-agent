"""Freeze a CPU-only review of cached Open-SWE recovery examples; never trains."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from source_intake import competition_exclusions
from heldout_exclusions import is_heldout

ROOT = Path(__file__).resolve().parents[2]


def header(line):
    head, separator, _ = line.partition(b'"messages":')
    if not separator:
        raise ValueError('missing metadata-first example layout')
    data = json.loads(head.rstrip().removesuffix(b',') + b'}')
    if not {'task', 'run'} <= set(data):
        raise ValueError('missing task/run identity')
    return data


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    out = ROOT / 'eval/lora/recovery-review-20261012'
    if out.exists():
        raise SystemExit('review already exists; keep its original evidence')
    source = ROOT / 'eval/lora/oswe_recovery_clean.jsonl'
    manifest_path = ROOT / 'eval/lora/sft_v8b_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    train_path, val_path = (ROOT / f'eval/lora/sft_v8b_{s}.jsonl' for s in ('train', 'val'))
    with train_path.open('rb') as f:
        train_tasks = {header(line)['task'] for line in f if line.strip()}
    with val_path.open('rb') as f:
        val_tasks = {header(line)['task'] for line in f if line.strip()}
    val_repos = {r.lower() for r in manifest['val_repos_public']}
    banned = competition_exclusions()
    counts, eligible, seen = Counter(), [], set()
    with source.open('rb') as f:
        for line in f:
            if not line.strip():
                continue
            h = header(line)
            k = h['task'], h['run']
            if k in seen:
                raise ValueError('duplicate source identity')
            seen.add(k)
            counts['input_examples'] += 1
            if h['task'] in banned or is_heldout(h):
                counts['reserved_metadata'] += 1
            elif h['task'] in val_tasks or (h.get('repo') or '').lower() in val_repos:
                counts['fixed_validation'] += 1
            elif h['task'] in train_tasks:
                counts['already_selected_training_task'] += 1
            else:
                eligible.append(h)
    # This review is bounded by the existing small clean-recovery pool, not a search for passing results.
    assert len(eligible) <= 20, 'pool grew; define a new review before consuming it'
    source_sha = sha(source)
    metadata_paths = [manifest_path, train_path, val_path, ROOT / 'experiments/process-v1/policy.json',
                      ROOT / 'official/competition/experiment-split-v1.json',
                      ROOT / 'eval/heldout/training-exclusions.json', ROOT / 'eval/heldout-v2/training-exclusions.json']
    metadata_paths += sorted((ROOT / 'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    alias = ROOT / 'eval/heldout-v2/source/repository-alias-exclusions-20261012.json'
    if alias.exists():
        metadata_paths.append(alias)
    plan = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_REVIEW_ONLY_NOT_TRAINING_ADMISSION',
        'question': 'Do already-cached, previously cleaned recovery trajectories survive fixed exclusions, source provenance and the actual16K cap?',
        'source': {'path': source.relative_to(ROOT).as_posix(), 'sha256': source_sha},
        'metadata_selection_counts': dict(counts), 'eligible': eligible,
        'fixed_public_validation_repositories': sorted(val_repos),
        'fixed_validation_tasks': sorted(val_tasks), 'existing_train_tasks_excluded': len(train_tasks),
        'checks_predeclared': ['existing structural tool contract', 'explicit same-path edit recovery observations',
                               'exact source command/observation provenance including unknowns',
                               'existing primary/secondary judge ratings and missing-context flags',
                               'official local tokenizer/template, no thought loss, max16384tokens'],
        'limits': {'max_review_examples': 20, 'training_token_cap': 16384, 'model_calls': 0, 'paid_calls': 0},
        'no_new_dataset_release_or_training': True,
        'caveats': ['Source-reported success and judge ratings do not replace executable repair verification.',
                    'Review all frozen examples, including failures; do not silently refill or change the split.'],
        'metadata_inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p)} for p in metadata_paths],
        'script_sha256': sha(Path(__file__)),
    }
    out.mkdir()
    with (out / 'plan.json').open('x', encoding='utf-8') as f:
        json.dump(plan, f, indent=2)
        f.write('\n')
    allow = {(h['task'], h['run']) for h in eligible}
    copied, records = 0, []
    with source.open('rb') as f, (out / 'candidates.jsonl').open('xb') as target:
        for line in f:
            if not line.strip():
                continue
            h = header(line)
            if (h['task'], h['run']) not in allow:
                continue
            target.write(line if line.endswith(b'\n') else line + b'\n')
            records.append({'task': h['task'], 'run': h['run'], 'source_row_sha256': hashlib.sha256(line).hexdigest()})
            copied += 1
    assert copied == len(allow) and sha(source) == source_sha
    receipt = {'copied_examples': copied, 'records': records,
               'plan_sha256': sha(out / 'plan.json'), 'candidates_sha256': sha(out / 'candidates.jsonl'),
               'source_unchanged': True, 'scope': 'Review draft only; excluded source bodies were not decoded.'}
    with (out / 'selection-receipt.json').open('x', encoding='utf-8') as f:
        json.dump(receipt, f, indent=2)
        f.write('\n')
    print(json.dumps({'review': str(out), 'copied_examples': copied, 'exclusions': dict(counts)}))


if __name__ == '__main__':
    main()
