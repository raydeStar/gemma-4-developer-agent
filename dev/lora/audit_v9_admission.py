"""Reconcile v9 training admission using metadata and token arrays, never decoding task text.

CPU-only: no model, tokenizer, network, inference, training or source-file mutation.
The output is evidence about retained artifacts, not a retroactive training receipt.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from heldout_exclusions import is_heldout


def digest(path, decompress=False):
    h = hashlib.sha256()
    opener = gzip.open if decompress else open
    with opener(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def rows(path):
    with Path(path).open(encoding='utf-8') as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def key(row):
    return row['task'], row['run']


def unique_index(records):
    result = {}
    for row in records:
        k = key(row)
        if k in result:
            raise ValueError('duplicate task/run key; the ledger must not vanish into a dictionary')
        result[k] = row
    return result


def token_record(row):
    ids, labels = row['input_ids'], row['labels']
    if len(ids) != len(labels) or len(ids) != row['n_tokens']:
        raise ValueError('token-array length mismatch')
    if any(type(x) is not int or x < 0 for x in ids):
        raise ValueError('invalid input token')
    if any(type(y) is not int or y not in (-100, x) for x, y in zip(ids, labels)):
        raise ValueError('label differs from its input token or ignore marker')
    mask = bytes(y != -100 for y in labels)
    if sum(mask) != row['assistant_tokens']:
        raise ValueError('assistant token counter disagrees with labels')
    return {
        'task': row['task'], 'run': row['run'], 'n_tokens': len(ids),
        'supervised_tokens': sum(mask[1:]),
        'supervised_tokens_before_causal_shift': sum(mask),
        'input_ids_sha256': hashlib.sha256(json.dumps(ids, separators=(',', ':')).encode()).hexdigest(),
        'mask': mask,
    }


def partition(records, cap):
    return ([r for r in records if r['n_tokens'] <= cap],
            [r for r in records if r['n_tokens'] > cap])


def separate_rendered(records, allowed_keys, reserved_keys):
    allowed, reserved = [], []
    for row in records:
        k = key(row)
        if k in reserved_keys:
            # Metadata only: never inspect/decode this reserved row's token arrays.
            reserved.append({name: row[name] for name in ('task', 'run', 'n_tokens', 'assistant_tokens')})
        elif k in allowed_keys:
            allowed.append(token_record(row))
        else:
            raise ValueError('rendered record not present in selected metadata')
    return unique_index(allowed), unique_index(reserved)


def summarize(records, meta):
    records = list(records)
    def distribution(field):
        result = defaultdict(lambda: Counter())
        for r in records:
            m = meta[key(r)]
            c = result[m[field]]
            c.update(examples=1, input_tokens=r['n_tokens'],
                     supervised_tokens=r['supervised_tokens'],
                     recorded_edit_recovery_events=m['masked_failed_edits'],
                     examples_with_recorded_edit_recovery=int(m['masked_failed_edits'] > 0))
        return {name: dict(values) for name, values in sorted(result.items())}
    return {
        'examples': len(records), 'distinct_tasks': len({r['task'] for r in records}),
        'distinct_repositories_as_recorded': len({meta[key(r)]['repo'] for r in records}),
        'input_tokens': sum(r['n_tokens'] for r in records),
        'supervised_tokens_after_causal_shift': sum(r['supervised_tokens'] for r in records),
        'zero_supervised_token_rows': sum(r['supervised_tokens'] == 0 for r in records),
        'recorded_edit_recovery_events': sum(meta[key(r)]['masked_failed_edits'] for r in records),
        'examples_with_recorded_edit_recovery': sum(meta[key(r)]['masked_failed_edits'] > 0 for r in records),
        'by_source': distribution('source'), 'by_engine_label': distribution('engine'),
    }


def build_report(root=ROOT, historical_metadata_review=False):
    paths = [root / 'experiments/process-v1/policy.json',
             root / 'official/competition/experiment-split-v1.json',
             root / 'eval/heldout/training-exclusions.json',
             root / 'eval/heldout-v2/training-exclusions.json',
             root / 'dev/lora/heldout_exclusions.py', root / 'dev/lora/train_qlora.py',
             root / 'dev/lora/render_sft.py', root / 'dev/lora/select_sft.py',
             root / 'eval/lora/sft_v8b_manifest.json',
             root / 'eval/lora/adapters-v9/sft_v9_r64__train_log.json']
    paths += sorted((root / 'eval/heldout-v2/source').glob('expansion-*/training-exclusions.json'))
    alias = root / 'eval/heldout-v2/source/repository-alias-exclusions-20261012.json'
    if alias.exists():
        paths.append(alias)
    policy = json.loads(paths[0].read_text())
    split = json.loads(paths[1].read_text())['splits']
    banned = set(policy['excluded_task_ids'])
    for group in ('confirmation', 'singleton_sentinel'):
        banned.update(t if isinstance(t, str) else t['instance_id'] for t in split[group])
    log_path = root / 'eval/lora/adapters-v9/sft_v9_r64__train_log.json'
    log = json.loads(log_path.read_text())
    args = log['args']
    cap = args['max_len']
    report = {'at_utc': datetime.now(timezone.utc).isoformat(), 'kind': 'CPU_METADATA_AND_TOKEN_ARRAY_AUDIT',
              'splits': {}, 'training_log': {
                  'args': {k: args.get(k) for k in ('rank', 'alpha', 'lr', 'epochs', 'grad_accum',
                           'max_len', 'no_4bit', 'seed', 'attention', 'attn', 'base_name')},
                  'planned_steps': log['steps'], 'recorded_optimizer_steps': len(log['history']),
                  'epochs': log['epochs'], 'val_loss_start': log.get('val_loss_start'),
                  'val_loss_end_field': log.get('val_loss_end')},
              'caveats': [
                  'No raw task text, source patch, thought text or token decoding in this report.',
                  'Current input hashes and saved training arguments are consistent evidence, not a historical per-example optimizer receipt.',
                  'Source engine labels alone do not establish scorer parity.',
                  'Recorded edit-recovery counts come from sanitization metadata, not an independently replayed behavior audit.',
                  'No training, inference, held-out content inspection, candidate edit or artifact upload occurred.',
                  'Loss-token shares measure label volume, not exact gradient contribution: trainer averages loss per example.',
                  'Exact token-sequence overlap is checked; repository alias and near-duplicate semantic coverage are not fully proven.']}
    all_meta, admitted_sets = {}, {}
    for group in ('train', 'val'):
        meta_path = root / f'eval/lora/sft_v8b_{group}.jsonl'
        meta, reserved_meta = {}, {}
        for r in rows(meta_path):
            k = key(r)
            if k in meta or k in reserved_meta:
                raise ValueError('duplicate selected key')
            if r['task'] in banned or is_heldout(r):
                if not historical_metadata_review:
                    raise ValueError('reserved/quarantined metadata collision; stop before rendered data inspection')
                reserved_meta[k] = {name: r.get(name) for name in ('source', 'engine')}
                continue
            public = ':' in r['run']
            meta[k] = {**{name: r[name] for name in ('task', 'run', 'source')},
                       'engine': r.get('engine', 'public'),
                       'repo': r.get('repo') or (r['task'].rsplit('-', 1)[0] if public else r['task'].rsplit('_', 1)[0]),
                       'masked_failed_edits': r.get('sanitized', {}).get('masked_failed_edits', 0)}
        v9_path = root / f'eval/lora/rendered_sft_v9_{group}.jsonl'
        v8_path = root / f'eval/lora/rendered_sft_v8b_{group}.jsonl'
        gz_path = root / f'dev/colab/kaggle_data/rendered_sft_v9_{group}.jsonl.gz'
        v9, reserved_v9 = separate_rendered(rows(v9_path), set(meta), set(reserved_meta))
        v8, reserved_v8 = separate_rendered(rows(v8_path), set(meta), set(reserved_meta))
        if set(reserved_v9) != set(reserved_v8):
            raise ValueError('reserved metadata identities differ across render versions')
        if set(v9) != set(v8):
            raise ValueError('v8b/v9 rendered identities differ')
        changed_inputs, newly_labeled, removed = 0, 0, 0
        for k, r in v9.items():
            old = v8[k]
            changed_inputs += r['input_ids_sha256'] != old['input_ids_sha256']
            if len(r['mask']) != len(old['mask']):
                raise ValueError('v8b/v9 mask length differs')
            newly_labeled += sum(b and not a for a, b in zip(old['mask'], r['mask']))
            removed += sum(a and not b for a, b in zip(old['mask'], r['mask']))
        admitted, skipped = partition(v9.values(), cap)
        equality = digest(v9_path) == digest(gz_path, decompress=True)
        if changed_inputs or newly_labeled or not equality:
            raise ValueError('rendered/staged or mask-only integrity check failed')
        selected_missing = [meta[k] for k in sorted(set(meta) - set(v9))]
        report['splits'][group] = {
            'selected_examples_including_reserved': len(meta) + len(reserved_meta),
            'selected_currently_eligible_metadata': len(meta),
            'rendered_currently_eligible_only': summarize(v9.values(), meta),
            'trainer_admitted': summarize(admitted, meta), 'trainer_length_skipped': summarize(skipped, meta),
            'selection_absent_from_rendered_count': len(selected_missing),
            'selection_absent_from_rendered_by_source': dict(Counter(r['source'] for r in selected_missing)),
            'selection_absent_from_rendered_reason': 'not inferred; rendering exclusion log not bound here' if selected_missing else None,
            'v8b_v9_input_sequences_identical': changed_inputs == 0,
            'v9_newly_supervised_positions': newly_labeled,
            'v9_positions_removed_from_loss': removed,
            'staged_gzip_decompresses_to_current_rendered_file': equality,
            'current_exclusion_metadata_collisions': len(reserved_meta),
            'reserved_metadata_only': {
                'selected': len(reserved_meta), 'rendered': len(reserved_v9),
                'by_source': dict(Counter(r['source'] for r in reserved_meta.values())),
                'within_trainer_cap_by_stored_length': sum(r['n_tokens'] <= cap for r in reserved_v9.values()),
                'over_trainer_cap_by_stored_length': sum(r['n_tokens'] > cap for r in reserved_v9.values()),
                'token_arrays_inspected_or_decoded': False,
                'length_verified_against_token_array': False}}
        paths += [meta_path, v9_path, v8_path, gz_path]
        all_meta[group], admitted_sets[group] = meta, admitted
    train, val = admitted_sets['train'], admitted_sets['val']
    overlap = {r['task'] for r in train} & {r['task'] for r in val}
    if overlap:
        raise ValueError('task overlap in training/validation')
    report['split_checks'] = {
        'admitted_task_overlap': len(overlap),
        'admitted_exact_input_sequence_overlap': len({r['input_ids_sha256'] for r in train} & {r['input_ids_sha256'] for r in val}),
        'public_repository_overlap_as_recorded': len(
            {all_meta['train'][key(r)]['repo'] for r in train if all_meta['train'][key(r)]['source'] != 'own'} &
            {all_meta['val'][key(r)]['repo'] for r in val if all_meta['val'][key(r)]['source'] != 'own'}),
        'own_data_repository_overlap_as_recorded': sorted(
            {all_meta['train'][key(r)]['repo'] for r in train if all_meta['train'][key(r)]['source'] == 'own'} &
            {all_meta['val'][key(r)]['repo'] for r in val if all_meta['val'][key(r)]['source'] == 'own'})}
    n = len(train) + report['splits']['train']['reserved_metadata_only']['within_trainer_cap_by_stored_length']
    accum = args['grad_accum']
    planned = math.ceil(n * args['epochs'] / accum)
    report['optimizer_accounting'] = {
        'recomputed_planned_steps': planned,
        'matches_saved_step_count': planned == log['steps'] == len(log['history']),
        'epoch_one_completed_updates_expected': n // accum,
        'epoch_one_completed_updates_recorded': log['epochs'][0]['step'],
        'epoch_one_examples_after_last_completed_update': n % accum,
        'checkpoint_boundary_note': 'Trainer saves epoch one without flushing a partial accumulation; these last examples have not contributed an optimizer update to that checkpoint. Their row identities are not established by this report.'}
    if not report['optimizer_accounting']['matches_saved_step_count']:
        raise ValueError('training step accounting mismatch')
    report['state'] = ('HISTORICAL_AUDIT_ONLY_SOURCE_CONTAINS_CURRENTLY_RESERVED_ROWS'
                       if any(s['current_exclusion_metadata_collisions'] for s in report['splits'].values())
                       else 'HISTORICAL_AUDIT_ONLY')
    report['training_release_approved'] = False
    report['caveats'].append('Reserved-row lengths are stored metadata only; their token arrays are neither validated nor decoded. The original strict admission stop remains valid; this historical review does not admit the source for training.')
    report['inputs'] = [{'path': p.relative_to(root).as_posix(), 'bytes': p.stat().st_size,
                         'sha256': digest(p)} for p in paths]
    report['audit_script_sha256'] = digest(Path(__file__))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--historical-metadata-review', action='store_true',
                    help='report current reservations without inspecting their token arrays; never approves a training release')
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit('refusing to overwrite an earlier audit')
    report = build_report(historical_metadata_review=args.historical_metadata_review)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
    print(json.dumps({'out': str(args.out), 'train_admitted': report['splits']['train']['trainer_admitted'],
                      'train_skipped': report['splits']['train']['trainer_length_skipped'],
                      'optimizer_accounting': report['optimizer_accounting']}))


if __name__ == '__main__':
    main()
