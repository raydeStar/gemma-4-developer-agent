"""Verify untouched inputs and bind every copied source/test file to its origin."""
from prepare_audit import OUT, PRIOR, ROOT, load, save, sha


def main():
    failures, records = [], []
    frozen = load(PRIOR / 'freeze.json')['files']
    for relative, digest in frozen.items():
        if sha(PRIOR / relative) != digest:
            failures.append('prior:' + relative)
    selections = {r['task']: r for r in load(OUT / 'selection-v2.json')['records']}
    for row in load(OUT / 'public-manifest.json')['records']:
        task = row['task']
        base = OUT / 'public' / task
        for relative, digest in row['members'].items():
            if sha(base / relative) != digest:
                failures.append('public:' + task + '/' + relative)
        versions = {'base': row['members'].copy()}
        for version in ('a', 'b'):
            expected = row['members'].copy()
            for relative in selections[task]['changed_files_union_for_observation_only']:
                own = PRIOR / 'intake' / task / version / relative
                if own.exists():
                    expected[relative] = sha(own)
            versions[version] = expected
        records.append({'task': task, 'versions': versions})
    for row in load(OUT / 'plan.json')['eligibility_sources']:
        if sha(ROOT / row['path']) != row['sha256']:
            failures.append('eligibility:' + row['path'])
    save(OUT / 'integrity-expected.json', {'prior_files_checked': len(frozen),
         'input_mismatches': failures, 'records': records})
    print('Input mismatches:', len(failures), '; prior frozen files:', len(frozen))
    assert not failures


if __name__ == '__main__':
    main()
