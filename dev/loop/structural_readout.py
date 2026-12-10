"""Metadata-only structural development readout; no task or hidden-test text emitted."""
import argparse
import ast
from collections import Counter
import importlib.util
import json
import math
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from dev.loop.project_hosted_time import project
SPEC=importlib.util.spec_from_file_location('trace_reader',ROOT/'eval/day-20261013/d-12b/read_results.py')
TRACE=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(TRACE)


def proven_agent_indent_failure(row):
    """Prove a line-one indentation failure from the applied agent diff alone.

    Other collection errors remain unscoreable. A model removing a module's
    enclosing class is a failed fix, not a reason to excuse its attempt.
    """
    if row.get('resolved') or row.get('test_exit_code') != 4:
        return None
    tail = row.get('test_output_tail') or ''
    if 'IndentationError: unexpected indent' not in tail:
        return None
    matches = re.findall(r'File "[^"\n]*/workspace/([^"\n]+\.py)", line 1\b', tail)
    for source in matches:
        marker = f'diff --git a/{source} b/{source}\n'
        patch = row.get('patch') or ''
        if patch.count(marker) != 1:
            continue
        section = patch.split(marker, 1)[1].split('\ndiff --git ', 1)[0]
        lines = section.splitlines()
        hunk = next((i for i, line in enumerate(lines) if line.startswith('@@ ')), None)
        if hunk is None:
            continue
        header = re.fullmatch(r'@@ -1(?:,(\d+))? \+1(?:,(\d+))? @@.*', lines[hunk])
        if not header:
            continue
        old_expected, new_expected = (int(n) if n is not None else 1 for n in header.groups())
        old_seen = 0
        new_lines = []
        malformed = False
        for line in lines[hunk + 1:]:
            if line.startswith('@@ '):
                break
            if line.startswith('\\ No newline at end of file'):
                continue
            if not line or line[0] not in ' +-':
                malformed = True
                break
            old_seen += line[0] in ' -'
            if line[0] in ' +':
                new_lines.append(line[1:])
        if malformed or old_seen != old_expected or len(new_lines) != new_expected or not new_lines:
            continue
        try:
            ast.parse('\n'.join(new_lines) + '\n')
        except IndentationError as error:
            if error.lineno == 1 and error.msg == 'unexpected indent':
                return {'cause': 'agent_patch_leading_indentation', 'source_path': source, 'line': 1}
        except SyntaxError:
            pass
    return None


def classify(row):
    error=row.get('error_message') or row.get('exception') or ''
    tail=row.get('test_output_tail') or ''
    import_failure=any(s in tail for s in ('ConftestImportFailure','ImportError while loading conftest'))
    code=row.get('test_exit_code')
    collection_failure='ERROR collecting' in tail or code in (2,3,4,5)
    verifier_error=error.startswith(('Snapshot file not found:', 'Missing test specification',
                                    'Failed to apply test_patch:', 'Evaluation error:'))
    transport_error=(error.startswith('Sandbox execution error: litellm.')
                     and ('OpenAIException - Connection error.' in error or 'APIConnectionError' in error))
    if row.get('skipped'):outcome='INCOMPLETE'
    elif row.get('exception') or verifier_error or transport_error:outcome='UNSCOREABLE'
    elif proven_agent_indent_failure(row):outcome='FAIL_AGENT_PATCH'
    elif import_failure or collection_failure:outcome='UNSCOREABLE'
    elif 'timeout' in error.lower():outcome='FAIL_TIMEOUT'
    elif row.get('resolved') is True and (code!=0 or error):outcome='UNSCOREABLE'
    elif row.get('resolved') is True:outcome='PASS'
    else:outcome='FAIL'
    return outcome,import_failure,collection_failure


def read_arm(root,bundle,expected):
    data=json.loads((root/'summary.json').read_text())
    raw=[r for r in data['runs'] if r['bundle']==bundle]
    ids=[r['task'] for r in raw]
    if len(ids)!=len(set(ids)) or not set(ids)<=set(expected):
        raise ValueError('Duplicate or unexpected task results')
    if bundle in ('v5a-guardplus','v5b-g4edit'):
        binding=ROOT/'eval/dev-loop/20261014-morning/cpu-bindings'/f'{bundle}-compiled.json'
        schemas=json.loads(binding.read_text())['compiled']['tools']
    elif bundle=='v4-editguard':
        schemas=json.loads((ROOT/'eval/day-20261013/d-12b/tools.json').read_text())
    else:
        raise ValueError('Unknown structural arm; exact tool schema binding required')
    rows=[]
    for r in raw:
        outcome,imp,collection=classify(r)
        paths=list(root.glob(f"groups/*/results/{bundle}/traces/trace_{r['task']}.json"))
        if len(paths)>1:raise ValueError('Ambiguous trace provenance')
        trace=TRACE.trace_counts(json.loads(paths[0].read_text()),schemas) if paths else None
        rows.append({'task':r['task'],'repo':r['task'].split('_')[0],'outcome':outcome,
            'resolved':outcome=='PASS','timeout':outcome=='FAIL_TIMEOUT',
            'evaluator_conftest_import_failure':imp and outcome!='FAIL_AGENT_PATCH',
            'collection_failure':collection and outcome!='FAIL_AGENT_PATCH',
            'raw_verifier_import_failure':imp,'raw_test_exit_code':r.get('test_exit_code'),
            'error_message':r.get('error_message'),
            'agent_patch_failure_proof':proven_agent_indent_failure(r) if outcome=='FAIL_AGENT_PATCH' else None,
            'wall_seconds':r.get('wall_seconds'),'trace':trace})
    good_time=all(isinstance(r['wall_seconds'],(int,float)) and not isinstance(r['wall_seconds'],bool)
        and math.isfinite(r['wall_seconds']) and r['wall_seconds']>0 for r in rows)
    stall_dump=(root/'stall_dumps.txt').exists()
    complete=(not stall_dump and set(ids)==set(expected)
              and all(r['outcome'] not in ('INCOMPLETE','UNSCOREABLE') for r in rows))
    counts=Counter(r['outcome'] for r in rows)
    report={'scheduled':len(expected),'returned':len(rows),'scoreable':sum(r['outcome'] not in ('INCOMPLETE','UNSCOREABLE') for r in rows),
        'resolved':counts['PASS'],'timeouts':counts['FAIL_TIMEOUT'],'outcomes':dict(counts),
        'complete_scoreable':complete,'timing_complete':good_time and len(rows)==len(expected),
        'total_wall_seconds':sum(r['wall_seconds'] for r in rows) if good_time else None,
        'trace_coverage':sum(r['trace'] is not None for r in rows),
        'schema_invalid_calls':sum(r['trace']['schema_invalid_calls'] for r in rows if r['trace']),
        'identical_repeated_calls':sum(r['trace']['identical_repeated_calls'] for r in rows if r['trace']),
        'evaluator_conftest_import_failures':sum(r['evaluator_conftest_import_failure'] for r in rows),
        'agent_patch_syntax_failures':counts['FAIL_AGENT_PATCH'],
        'server_stall_recorded':stall_dump,
        'rows':rows}
    if complete and good_time:
        report['runtime_projection']=project(raw,'wall_seconds',scale=1,task_counts=(50,),overheads=(0,),
                                            limit=250,expected_tasks=len(expected))
    return report


def select_sanity_arm(arms):
    """An infrastructure-broken pair cannot nominate its less broken half."""
    if set(arms)!={'v5a-guardplus','v5b-g4edit'}:
        return None
    if not all(r['complete_scoreable'] and r['timing_complete'] and r['trace_coverage']==12
               for r in arms.values()):
        return None
    return min(arms,key=lambda b:(-arms[b]['resolved'],arms[b]['timeouts'],
                                 arms[b]['total_wall_seconds'],b!='v5a-guardplus'))


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path)
    p.add_argument('--phase',choices=['restore21','sanity12','full54'],required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    config=json.loads((a.root/'summary.json').read_text())['config']
    expected=config['tasks'];bundles=config['bundles']
    required={'restore21':21,'sanity12':12,'full54':54}[a.phase]
    if len(expected)!=len(set(expected)) or len(expected)!=required:raise ValueError('Wrong phase denominator')
    queue=json.loads((ROOT/'eval/dev-loop/20261014-morning/gpu-dataset/queue.json').read_text())
    frozen=queue['full54_tasks'] if a.phase=='full54' else queue['configs'][a.phase]['tasks']
    if expected!=frozen:raise ValueError('Task cohort/order differs from frozen development queue')
    if a.phase!='restore21' and Counter(t.split('_')[0] for t in expected).keys()!={'marshmallow','pvlib','pydicom','sqlfluff'}:
        raise ValueError('All four repositories required')
    arms={b:read_arm(a.root,b,expected) for b in bundles}
    report={'phase':a.phase,'arms':arms,'development_only':True,'upload_authorized':False}
    if a.phase=='sanity12':
        # Selection is provisional until traces are reviewed for catastrophic tool/protocol failure.
        report['provisional_stronger_arm']=select_sanity_arm(arms)
        report['requires_catastrophic_failure_review']=True
    if a.phase=='full54':
        if len(bundles)!=2 or 'v4-editguard' not in bundles:raise ValueError('Full panel requires paired v4-editguard')
        candidate=next(b for b in bundles if b!='v4-editguard');left=arms['v4-editguard'];right=arms[candidate]
        report['candidate']=candidate
        report['solve_delta']=right['resolved']-left['resolved']
        report['passes_development_gate']=(all(r['complete_scoreable'] and r['timing_complete'] and r['trace_coverage']==54 for r in arms.values())
            and report['solve_delta']>=5 and right['timeouts']<=left['timeouts']
            and right.get('runtime_projection',{}).get('passes') is True)
        l={r['task']:r for r in left['rows']};r={r['task']:r for r in right['rows']}
        valid=[t for t in expected if t in l and t in r and all(x[t]['outcome'] not in ('INCOMPLETE','UNSCOREABLE') for x in (l,r))]
        report['paired']=dict(Counter('win' if r[t]['resolved'] and not l[t]['resolved'] else
             'loss' if l[t]['resolved'] and not r[t]['resolved'] else 'tie' for t in valid))
        report['complete_pairs']=len(valid)
    a.output.write_text(json.dumps(report,indent=2))
    compact={k:v for k,v in report.items() if k!='arms'}
    compact['arms']={b:{k:v for k,v in r.items() if k not in ('rows','runtime_projection')} for b,r in arms.items()}
    print(json.dumps(compact,indent=2))

if __name__=='__main__':main()
