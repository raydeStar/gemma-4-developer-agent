"""Add a declared light-dependency roster; preserve the original source and every receipt."""
import collections
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.request

HERE = Path(__file__).resolve().parent
REPOS = ['yt-dlp/yt-dlp', 'getsentry/sentry-python', 'beeware/briefcase',
         'reframe-hpc/reframe', 'wemake-services/wemake-python-styleguide',
         'asdf-format/asdf', 'reagento/dishka', 'python-wheel-build/fromager']
FIELDS = 'instance_id repo base_commit patch test_patch problem_statement hints_text created_at'.split()


def write(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')


def main():
    import pyarrow.parquet as pq
    target = HERE / 'source/expansion-20261012'
    stage = HERE.parent / 'handoff-20261012/heldout-v2/expansion-preparation'
    assert not target.exists() and not stage.exists(), 'Preserve an earlier preparation; no silent retries.'
    stage.mkdir()
    inventory = json.loads((HERE / 'source/contamination-inventory.json').read_text())
    known = set(inventory['repositories'])
    aliases = []
    for repo in REPOS:
        request = urllib.request.Request('https://api.github.com/repos/' + repo,
                                         headers={'User-Agent': 'heldout-roster-audit'})
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        assert repo.lower() not in known and data['full_name'].lower() not in known
        # Check owner changes and separator spellings conservatively, before reading task contents.
        stem = re.sub('[-_]', '', repo.split('/')[-1]).lower()
        assert not [name for name in known if re.sub('[-_]', '', name.split('/')[-1]).lower() == stem]
        aliases.append({'requested': repo, 'full_name': data['full_name'], 'github_id': data['id']})
    write(stage / 'plan.json', {
        'created_utc': datetime.now(timezone.utc).isoformat(), 'repositories': REPOS,
        'reason': 'Original roster lost two repositories to confirmed training aliases and several to infrastructure failures.',
        'selection': 'Same recent-first, 1-3 files, 5-80 changed lines, at most 30 candidates per repository; no task-content hand selection.',
        'validation': 'Unchanged gold twice / empty twice, offline, each under 300 seconds; no previous attempts retried.',
        'release': '80-120 tasks; at least eight repositories; at most 20 percent from one repository.',
        'repository_identity': aliases})
    source = []
    for path in sorted((HERE / 'source').glob('test-*.parquet')):
        source.extend(pq.read_table(path, filters=[('repo', 'in', REPOS)]).to_pylist())
    original = {row['instance_id']: row for row in json.loads((HERE / 'source/metadata.json').read_text())}
    selected = collections.defaultdict(list)
    rows = []
    for raw in source:
        iid = raw['repo'].split('/')[-1] + '_' + raw['instance_id'].rsplit('-', 1)[1]
        row = dict(original[iid])
        assert row['prefilter_reasons'] == ['repository_not_in_initial_light_dependency_roster']
        assert iid not in inventory['instances'] and raw['instance_id'] not in inventory['instances']
        reasons = []
        files = re.findall(r'^diff --git a/(.*?) b/', raw['patch'] or '', re.M)
        changed = sum(line.startswith(('+', '-')) and not line.startswith(('+++', '---'))
                      for line in (raw['patch'] or '').splitlines())
        if not (1 <= len(files) <= 3 and 5 <= changed <= 80): reasons.append('outside_preferred_patch_size')
        if not raw['test_patch'] or not raw['problem_statement']: reasons.append('missing_test_or_problem')
        if raw['created_at'] < '2023': reasons.append('older_than_initial_2023_plus_roster')
        row.update(gold_files=files, changed_lines=changed, prefilter_reasons=reasons,
                   reason=reasons[0] if reasons else 'awaiting_validation', selection_revision='expansion-20261012')
        rows.append(row)
        if not reasons: selected[raw['repo']].append((raw, row))
    tasks, profiles = [], {}
    for repo, items in selected.items():
        items.sort(key=lambda pair: (pair[0]['created_at'], pair[1]['instance_id']), reverse=True)
        newest = items[0][0]
        profiles[repo.split('/')[-1]] = {'repo': repo, 'recipe_source_instance': newest['instance_id'],
            'requirements': newest['requirements'], 'install_config': newest['install_config'],
            'version': newest['version'], 'target_kept': 16}
        for index, (raw, row) in enumerate(items):
            if index >= 30:
                row['prefilter_reasons'].append('outside_first_30_recent_candidates_per_repo')
                row['reason'] = row['prefilter_reasons'][0]
                continue
            task = {key: raw.get(key, '') for key in FIELDS}
            task.update(instance_id=row['instance_id'], hints_text='')
            tasks.append(task)
    write(stage / 'metadata.json', rows)
    write(stage / 'environment-profiles.json', profiles)
    with (stage / 'tasks-all.jsonl').open('x') as stream:
        stream.write(''.join(json.dumps(task) + '\n' for task in tasks))
    write(stage / 'training-exclusions.json', {'selected_repositories': sorted({*REPOS, *(a['full_name'] for a in aliases)}),
        'instance_ids': [row['instance_id'] for row in rows],
        'source_instance_ids': [row['source_instance_id'] for row in rows],
        'reason': 'All instances were already reserved by v2; additionally reserve every future example from these repositories.'})
    write(stage / 'provenance.json', {'created_utc': datetime.now(timezone.utc).isoformat(),
        'parent_provenance_sha256': hashlib.sha256((HERE / 'source/provenance.json').read_bytes()).hexdigest(),
        'plan_sha256': hashlib.sha256((stage / 'plan.json').read_bytes()).hexdigest(),
        'rows_considered': len(rows), 'candidate_count': len(tasks),
        'candidate_counts': dict(collections.Counter(task['repo'] for task in tasks))})
    stage.rename(target)
    print(json.dumps({'candidates': len(tasks), 'by_repo': dict(collections.Counter(task['repo'] for task in tasks))}))


if __name__ == '__main__': main()
