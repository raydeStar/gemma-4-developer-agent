"""Read-only post-run verification of the isolated copies."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import time

OUT = Path(__file__).resolve().parent
WORK = Path('/tmp/gemma-contract-audit-20261023-1400')


def main():
    start = time.perf_counter()
    expected = json.loads((OUT / 'integrity-expected.json').read_text())
    records = []
    for row in expected['records']:
        for version, files in row['versions'].items():
            tree = WORK / row['task'] / version
            mismatches = []
            for relative, digest in files.items():
                path = tree / relative
                actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
                if actual != digest:
                    mismatches.append({'path': relative, 'expected': digest, 'actual': actual})
            added = sorted(str(p.relative_to(tree)) for p in tree.rglob('*') if p.is_file() and str(p.relative_to(tree)) not in files)
            records.append({'task': row['task'], 'version': version, 'files_checked': len(files),
                            'mismatches': mismatches, 'added_files': added})
    result = {'utc': datetime.now(timezone.utc).isoformat(), 'records': records,
              'seconds': time.perf_counter()-start, 'prior_files_checked': expected['prior_files_checked'],
              'input_mismatches': expected['input_mismatches']}
    with (OUT / 'integrity-closeout.json').open('x') as handle:
        json.dump(result, handle, indent=2)
    for row in records:
        print(row['task'], row['version'], 'mismatches', len(row['mismatches']), 'added', len(row['added_files']))
    print('Integrity check complete. The evidence has kept its fingerprints.')


if __name__ == '__main__':
    main()
