"""CPU-only expected sampler ledger, explicitly not a historical execution receipt."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random

from heldout_exclusions import is_heldout
from source_intake import competition_exclusions

ROOT = Path(__file__).resolve().parents[2]


def rendered_header(line):
    head, separator, _ = line.partition(b'"input_ids":')
    if not separator:
        raise ValueError('Missing metadata-first rendered boundary')
    row = json.loads(head.rstrip().removesuffix(b',') + b'}')
    if set(row) != {'task', 'run', 'n_tokens'}:
        raise ValueError('Unexpected rendered header; stop before token arrays')
    return row


def expected_draws(count, epochs, seed, accumulation):
    rng = random.Random(seed)
    order = [i for _ in range(math.ceil(epochs)) for i in rng.sample(range(count), count)]
    order = order[:int(count * epochs)]
    return [{'draw': k + 1, 'row_index': i, 'optimizer_step': k // accumulation + 1,
             'ends_optimizer_step': (k + 1) % accumulation == 0 or k + 1 == len(order)}
            for k, i in enumerate(order)]


def checkpoint_counts(draws, processed):
    seen = draws[:processed]
    applied_end = max((d['draw'] for d in seen if d['ends_optimizer_step']), default=0)
    return {'processed_draws': processed, 'optimizer_applied_draws': applied_end,
            'pending_gradient_draws': processed - applied_end,
            'optimizer_steps': sum(d['ends_optimizer_step'] for d in seen)}


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def main():
    out = ROOT / 'eval/handoff-20261012'
    plan_path = out / 'v9-exposure-reconstruction-plan-20261012.json'
    result_path = out / 'v9-exposure-reconstruction-20261012.json'
    ledger_path = out / 'v9-exposure-reconstructed-draws-20261012.jsonl'
    if any(p.exists() for p in (plan_path, result_path, ledger_path)):
        raise SystemExit('Existing exposure evidence preserved; no rerun.')
    rendered = ROOT / 'eval/lora/rendered_sft_v9_train.jsonl'
    log_path = ROOT / 'eval/lora/adapters-v9/sft_v9_r64__train_log.json'
    log = json.loads(log_path.read_text(encoding='utf-8'))
    args = log['args']
    write_new(plan_path, {'at_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Metadata first; eligible token arrays only, no token decoding, model imports or execution.',
        'inputs': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in (rendered, log_path, ROOT / 'dev/lora/train_qlora.py', Path(__file__))},
        'historical_execution_claim': False, 'model_calls': 0, 'training_admission': False})
    banned = competition_exclusions()
    records, skipped, reserved = [], 0, []
    with rendered.open('rb') as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            header = rendered_header(line)
            if header['task'] in banned or is_heldout(header):
                reserved.append({**header, 'line_number': line_number})
                if header['n_tokens'] <= args['max_len']:
                    raise ValueError('Reserved metadata within admission cap; do not reconstruct')
                continue
            if header['n_tokens'] > args['max_len']:
                skipped += 1
                continue
            row = json.loads(line)
            if len(row['input_ids']) != header['n_tokens'] or len(row['labels']) != header['n_tokens']:
                raise ValueError('Retained token-array length mismatch')
            records.append({**header, 'line_number': line_number,
                'source': header['run'].split(':', 1)[0] if ':' in header['run'] else 'own',
                'supervised_tokens': sum(x != -100 for x in row['labels'][1:]),
                'retained_row_sha256': hashlib.sha256(line).hexdigest()})
    draws = expected_draws(len(records), args['epochs'], args['seed'], args['grad_accum'])
    comparisons = []
    ending = [d for d in draws if d['ends_optimizer_step']]
    if len(ending) != len(log['history']):
        raise ValueError('Reconstructed step count differs from saved history')
    for draw, historical in zip(ending, log['history']):
        n = records[draw['row_index']]['supervised_tokens']
        comparisons.append({'step': draw['optimizer_step'], 'expected_last_example_tokens': n,
                            'recorded_last_example_tokens': historical['tokens'],
                            'matches': n == historical['tokens'] and draw['optimizer_step'] == historical['step']})
    checkpoints = []
    for checkpoint in log['epochs']:
        processed = min(len(draws), checkpoint['epoch'] * len(records))
        counts = checkpoint_counts(draws, processed)
        applied = draws[:counts['optimizer_applied_draws']]
        source_draws = Counter(records[d['row_index']]['source'] for d in applied)
        source_tokens = Counter()
        for d in applied:
            rec = records[d['row_index']]
            source_tokens[rec['source']] += rec['supervised_tokens']
        checkpoints.append({'epoch': checkpoint['epoch'], **counts,
            'recorded_optimizer_steps': checkpoint['step'],
            'step_count_matches': counts['optimizer_steps'] == checkpoint['step'],
            'applied_draws_by_source': dict(source_draws),
            'applied_supervised_tokens_by_source': dict(source_tokens),
            'pending_examples': [records[d['row_index']] for d in draws[counts['optimizer_applied_draws']:processed]]})
    with ledger_path.open('x', encoding='utf-8') as stream:
        for draw in draws:
            stream.write(json.dumps({**draw, **records[draw['row_index']]}) + '\n')
    result = {'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'RECONSTRUCTED_NOT_HISTORICAL_RECEIPT',
        'admitted_examples': len(records), 'eligible_overlength_skipped': skipped,
        'reserved_rows_metadata_only': reserved, 'reserved_token_arrays_decoded': False,
        'expected_draws': len(draws), 'step_token_checks': comparisons,
        'matching_step_token_counts': sum(c['matches'] for c in comparisons),
        'checkpoints': checkpoints, 'actual_historical_per_example_execution_proven': False,
        'assumptions': ['Current retained file content/order equals historical training input.',
                        'No intervening Python random use during model/library setup after random.seed.',
                        'Python random.sample behavior matches the historical interpreter.'],
        'limitations': ['Step tokens report only the last example in each optimizer batch, not total batch tokens.',
                        'Matching token counts are consistency evidence, not unique example hashes.',
                        'No historical optimizer-state or pre-save logits reconstructed.',
                        'No measured causal explanation of repair regression.'],
        'training_admission': False,
        'ledger_sha256': hashlib.sha256(ledger_path.read_bytes()).hexdigest()}
    write_new(result_path, result)
    print(json.dumps({'state': result['state'], 'examples': len(records), 'draws': len(draws),
                      'matching_step_tokens': result['matching_step_token_counts'],
                      'step_checks': len(comparisons), 'checkpoints': checkpoints}))


if __name__ == '__main__':
    main()
