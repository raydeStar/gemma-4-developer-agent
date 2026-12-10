"""Read additive roster revisions while retaining the original selection evidence."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sources():
    return [HERE / 'source', *sorted((HERE / 'source').glob('expansion-*'))]


def alias_exclusions():
    return {r.lower() for r in json.loads(
        (HERE / 'source/repository-alias-exclusions-20261012.json').read_text())['repositories']}


def metadata():
    rows = {}
    for source in sources():
        for row in json.loads((source / 'metadata.json').read_text()):
            iid = row['instance_id']
            if iid in rows:
                assert rows[iid]['repo'] == row['repo']
                assert rows[iid]['base_commit'] == row['base_commit']
                assert rows[iid]['prefilter_reasons'] == ['repository_not_in_initial_light_dependency_roster']
                row['original_prefilter_reasons'] = rows[iid]['prefilter_reasons']
            rows[iid] = row
    excluded = alias_exclusions()
    for row in rows.values():
        if row['repo'].lower() in excluded:
            reason = 'repository_alias_present_in_training_inventory'
            row['prefilter_reasons'] = list(dict.fromkeys(row['prefilter_reasons'] + [reason]))
            row['status'], row['reason'] = 'dropped', reason
    return list(rows.values())


def profiles():
    result = {}
    for source in sources():
        more = json.loads((source / 'environment-profiles.json').read_text())
        assert not result.keys() & more.keys()
        result.update(more)
    return result


def task_files():
    return [source / 'tasks-all.jsonl' for source in sources()]


def task_file(iid):
    matches = []
    for path in task_files():
        if any(json.loads(line)['instance_id'] == iid for line in path.read_text().splitlines()):
            matches.append(path)
    assert len(matches) == 1, f'Expected one immutable task source for {iid}'
    return matches[0]
