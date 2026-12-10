"""Locate one frozen recovery candidate using only flat Parquet identity columns."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from source_intake import competition_exclusions
from heldout_exclusions import is_heldout

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'eval/lora/recovery-review-20261012/decision-prefix-review/upstream-metadata'
COLUMNS = ('instance_id', 'trajectory_id', 'repo', 'hf_dataset_name', 'license', 'language', 'resolved')
TASK = 'bufbuild_protovalidate-python_pr364'
TRAJECTORY = '2b29a024-35bf-4720-8866-5da912c6b2ef'
REPO = 'bufbuild/protovalidate-python'


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def identity_rows(parquet_file):
    """Validate scalar types before requesting the immutable column allowlist."""
    import pyarrow as pa
    schema = parquet_file.schema_arrow
    for name in COLUMNS:
        field = schema.field(name)
        valid = pa.types.is_integer(field.type) if name == 'resolved' else pa.types.is_string(field.type)
        if not valid:
            raise ValueError('non-scalar or unexpected identity field: ' + name)
    offset = 0
    for group in range(parquet_file.num_row_groups):
        table = parquet_file.read_row_group(group, columns=list(COLUMNS), use_threads=False)
        if table.column_names != list(COLUMNS):
            raise ValueError('unexpected projected columns; the ledger prefers a locked door')
        for within_group, row in enumerate(table.to_pylist()):
            yield group, within_group, offset + within_group, row
        offset += table.num_rows


def main():
    import pyarrow.parquet as pq
    from huggingface_hub import HfFileSystem
    plan_path = OUT / 'identity-scan-plan.json'
    log_path = OUT / 'identity-scan-files.jsonl'
    result_path = OUT / 'identity-scan-result.json'
    if any(p.exists() for p in (plan_path, log_path, result_path)):
        raise SystemExit('Existing evidence preserved; no automatic rerun.')
    if TASK in competition_exclusions() or is_heldout({'instance_id': TASK, 'repo': REPO}):
        raise SystemExit('Candidate is currently reserved.')
    receipt_path = OUT / 'dataset-info-receipt.json'
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    files = receipt['target_slice_files']
    plan = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'dataset_id': receipt['dataset_id'], 'revision': receipt['sha'],
        'source_receipt_sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'candidate': {'instance_id': TASK, 'trajectory_id': TRAJECTORY, 'repo': REPO},
        'files': files, 'columns': list(COLUMNS),
        'scope': 'Identity metadata only. No messages, tools, nested metadata, patches or task bodies.',
        'automatic_retry': False, 'model_calls': 0, 'training_admission': False,
    }
    write_new(plan_path, plan)
    fs = HfFileSystem(token=False)
    matches, identity_conflicts, scanned = [], [], 0
    with log_path.open('x', encoding='utf-8') as log:
        for index, path in enumerate(files):
            started = datetime.now(timezone.utc).isoformat()
            row_count = 0
            digest = hashlib.sha256()
            try:
                with fs.open('datasets/' + receipt['dataset_id'] + '/' + path, 'rb',
                             revision=receipt['sha'], block_size=65536) as stream:
                    pf = pq.ParquetFile(stream, pre_buffer=False)
                    for group, in_group, row_index, row in identity_rows(pf):
                        row_count += 1
                        digest.update((json.dumps(row, sort_keys=True, separators=(',', ':')) + '\n').encode())
                        if row['instance_id'] == TASK or row['trajectory_id'] == TRAJECTORY:
                            match = {'path': path, 'row_group': group, 'row_in_group': in_group,
                                     'row_index': row_index, **row}
                            if (row['instance_id'], row['trajectory_id'], row['repo']) == (TASK, TRAJECTORY, REPO):
                                matches.append(match)
                            else:
                                identity_conflicts.append(match)
                entry = {'file': path, 'started_at_utc': started, 'state': 'SCANNED',
                         'rows': row_count, 'projected_rows_sha256': digest.hexdigest()}
            except Exception as exc:
                entry = {'file': path, 'started_at_utc': started, 'state': 'ERROR',
                         'rows': row_count, 'error_type': type(exc).__name__, 'error': str(exc)}
                log.write(json.dumps(entry) + '\n')
                log.flush()
                raise
            log.write(json.dumps(entry) + '\n')
            log.flush()
            scanned += row_count
            print(json.dumps({'files_scanned': index + 1, 'of': len(files),
                              'metadata_rows': scanned, 'exact_matches': len(matches)}), flush=True)
    result = {'at_utc': datetime.now(timezone.utc).isoformat(), 'revision': receipt['sha'],
              'files_scanned': len(files), 'metadata_rows': scanned,
              'columns_decoded': list(COLUMNS), 'matches': matches, 'identity_conflicts': identity_conflicts,
              'trajectory_bodies_decoded': 0, 'patch_columns_decoded': 0,
              'replay_performed': False, 'training_admission': False,
              'plan_sha256': hashlib.sha256(plan_path.read_bytes()).hexdigest(),
              'file_log_sha256': hashlib.sha256(log_path.read_bytes()).hexdigest()}
    write_new(result_path, result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
