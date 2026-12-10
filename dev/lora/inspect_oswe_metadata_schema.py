"""Read pinned Parquet footer schemas only; never read trajectory or patch columns."""
from datetime import datetime, timezone
import json
from pathlib import Path

import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

ROOT = Path(__file__).resolve().parents[2]


def main():
    out = ROOT / 'eval/lora/recovery-review-20261012/decision-prefix-review/upstream-metadata'
    target = out / 'parquet-schemas.json'
    plan_path = out / 'schema-plan.json'
    if target.exists() or plan_path.exists():
        raise SystemExit('preserve earlier schema evidence')
    info = json.loads((out / 'dataset-info-receipt.json').read_text())
    files = [next(p for p in info['target_slice_files'] if '/' + source + '/' in p)
             for source in ('scale-swe', 'swe-rebench-v2')]
    plan = {'at_utc': datetime.now(timezone.utc).isoformat(), 'revision': info['sha'],
            'files': files, 'scope': 'Parquet footers/schema only; no row groups or data columns decoded.',
            'dataset_id': info['dataset_id'], 'model_calls': 0}
    with plan_path.open('x', encoding='utf-8') as stream:
        json.dump(plan, stream, indent=2)
        stream.write('\n')
    fs, rows = HfFileSystem(token=False), []
    for path in files:
        with fs.open('datasets/' + info['dataset_id'] + '/' + path, 'rb',
                     revision=info['sha'], block_size=65536) as stream:
            pf = pq.ParquetFile(stream)
            rows.append({'path': path, 'num_rows': pf.metadata.num_rows,
                         'row_groups': pf.metadata.num_row_groups,
                         'fields': [{'name': f.name, 'type': str(f.type)} for f in pf.schema_arrow]})
    with target.open('x', encoding='utf-8') as stream:
        json.dump({'revision': info['sha'], 'schemas': rows, 'data_rows_decoded': 0}, stream, indent=2)
        stream.write('\n')
    print(json.dumps(rows))


if __name__ == '__main__':
    main()
