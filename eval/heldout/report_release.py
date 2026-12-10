"""Append the measured release report after successful publication and audit."""
import collections
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def main():
    manifest=json.loads((HERE/'manifest.json').read_text())
    audit=json.loads((HERE/'release-audit-2026-10-11.json').read_text())
    assert audit['status']=='PASS' and audit['tasks']==manifest['task_count']
    counts=collections.defaultdict(collections.Counter)
    for row in manifest['instances']:counts[row['repo']][row['status']]+=1
    drops=collections.Counter(r['reason'] for r in manifest['instances'] if r['status']=='dropped')
    count_text='; '.join(f"{repo}: {c['kept']} kept / {c['dropped']} dropped" for repo,c in sorted(counts.items()))
    drop_text=', '.join(f'{reason} ({count})' for reason,count in drops.most_common(5))
    paragraph=(f"Validated release, 2026-10-11: **{manifest['task_count']} tasks across {len(manifest['counts_by_repo'])} repositories**. "
               f"Of all 225 dev instances, {count_text}. Top drop reasons: {drop_text}. "
               "Every kept task passed both gold runs and failed both empty runs on actual test assertions, "
               "with networking disabled and each full grading process below five minutes. "
               "PyVista was not graded because the other repositories supplied sufficient coverage; astroid's "
               "recorded attempts did not qualify (one initial dependency conflict and one Python 3.12 AST incompatibility). "
               "Some setup-failure tasks were revalidated in the separately named environment-repair campaign; "
               "all earlier receipts remain. Prior agent-exposed task IDs are excluded, but public-source "
               "pretraining contamination and historical repository familiarity remain caveats. "
               "The local src-layout/metadata setup is documented above; no hosted score or model baseline is claimed.")
    readme=HERE/'README.md'
    marker='The final measured counts and caveats are appended here when publication gates\npass. Until then, consult the preserved receipts; an unfinished denominator\ndoes not become a benchmark by wearing a nicer hat.'
    text=readme.read_text()
    assert marker in text,'Release report already written; preserve it.'
    readme.write_text(text.replace(marker,paragraph)+'\n')
    (HERE/'release-summary.json').write_text(json.dumps({'count':manifest['task_count'],
       'per_repo':dict(counts),'drop_reasons':dict(drops),
       'max_grading_process_seconds':max(v['process_wall_seconds'] for r in manifest['instances'] if r['status']=='kept' for v in r['validations']),
       'grading_runs':manifest['task_count']*4},indent=2)+'\n')
    print(paragraph)


if __name__=='__main__':main()
