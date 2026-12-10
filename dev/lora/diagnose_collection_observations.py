"""Summarize opaque validation diagnostics without exposing task bodies or paths."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import shlex

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'


def main():
    staged=json.loads((ROSTER/'input-staging/result.json').read_text())
    tasks={r['instance_id']:r for r in staged['rows']};rows=[]
    for iid in ('dbt-labs_dbt-common_pr314','dbt-labs_dbt-common_pr323'):
        record=tasks[iid];source=Path(record['opaque_dir'])/'evaluator-only.json'
        body=source.read_bytes()
        if hashlib.sha256(body).hexdigest()!=record['files']['evaluator-only.json']['sha256']:
            raise ValueError('Opaque source changed')
        data=json.loads(body);sections=re.split(r'(?=^diff --git )',data['patch'],flags=re.M)
        malformed=[]
        for index,section in enumerate(sections):
            if not section.strip():continue
            header=section.splitlines()[0]
            try:fields=shlex.split(header)
            except ValueError:fields=[]
            if len(fields)!=4 or fields[:2]!=['diff','--git']:
                malformed.append({'section_index':index,'header_bytes':len(header.encode()),'shlex_fields':len(fields),
                    'starts_git_header':header.startswith('diff --git '),
                    'prefix_is_whitespace':not section[:section.find('diff --git ')].strip() if 'diff --git ' in section else None})
        rows.append({'instance_id':iid,'diagnosis':'PATCH_HEADER_FRAMING_NOT_SUPPORTED','malformed_header_metadata':malformed})
    for iid in ('more-itertools_more-itertools_pr1095','more-itertools_more-itertools_pr503'):
        source=Path(tasks[iid]['opaque_dir'])/'initial-controls-v2/empty/report.json'
        report=json.loads(source.read_text());events=report['events'];counts=Counter((e['nodeid'],e['when']) for e in events)
        duplicate_keys={key for key,count in counts.items() if count>1}
        rows.append({'instance_id':iid,'diagnosis':'REPEATED_OR_UNEXPECTED_PHASE_NOT_ADMITTED',
            'report_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'collected_count':len(report['collected']),
            'event_count':len(events),'duplicate_node_phase_groups':len(duplicate_keys),
            'duplicate_phase_histogram':dict(Counter(phase for _,phase in duplicate_keys)),
            'duplicate_group_sizes':dict(Counter(counts[key] for key in duplicate_keys)),
            'outcome_histogram':dict(Counter(e['outcome'] for e in events)),
            'unknown_node_events':sum(e['nodeid'] not in report['collected'] for e in events),
            'pytest_exit_code':report['pytest_exit_code'],
            'cause_not_proven':'Collector does not preserve pytest report class or subtest metadata. Cannot distinguish subtest reports from duplicate runs from this receipt alone.'})
    receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'OPAQUE_COLLECTION_DIAGNOSTICS_RECORDED','rows':rows,
             'task_retries':0,'task_bodies_displayed':0,'patches_changed':0,'labels_admitted':0,'inference_calls':0}
    destination=ROSTER/'opaque-diagnostics-20261012.json'
    with destination.open('x') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
    print(json.dumps(receipt))


if __name__=='__main__':main()
