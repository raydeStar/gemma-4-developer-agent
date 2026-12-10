"""Audit CPU gold/empty controls using verdict and JUnit metadata only."""
import argparse
import collections
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def audit(root):
    data=json.loads((root/'summary.json').read_text())
    expected={(t,a) for t in data['config']['tasks'] for a in ('gold','empty')}
    actual=collections.Counter((r['task'],r['bundle']) for r in data['runs'])
    reasons=[];details=[]
    if set(actual)!=expected or any(n!=1 for n in actual.values()):
        reasons.append('Missing, extra or duplicate task/arm rows')
    for r in data['runs']:
        task,arm=r['task'],r['bundle']
        files=list((root/'groups').glob(f'*/{task}/{arm}/junit.xml'))
        tests=failures=errors=skipped=0
        if len(files)!=1:
            reasons.append(f'{task}/{arm}: expected one JUnit artifact, got {len(files)}')
        else:
            cases=ET.parse(files[0]).getroot().findall('.//testcase')
            tests=len(cases)
            failures=sum(c.find('failure') is not None for c in cases)
            errors=sum(c.find('error') is not None for c in cases)
            skipped=sum(c.find('skipped') is not None for c in cases)
        row_ok=(tests-skipped>0 and errors==0 and not r.get('exception') and not r.get('skipped')
                and r.get('resolved') is (arm=='gold') and r.get('test_exit_code')==(0 if arm=='gold' else 1)
                and (failures==0 if arm=='gold' else failures>0))
        if not row_ok:reasons.append(f'{task}/{arm}: result/JUnit gate failed')
        details.append({'task':task,'arm':arm,'resolved':r.get('resolved'),'test_exit_code':r.get('test_exit_code'),
            'tests':tests,'failures':failures,'errors':errors,'skipped':skipped,'pass':row_ok})
    return {'PASS':not reasons,'tasks':len(data['config']['tasks']),'rows':len(data['runs']),
            'gold_resolved':sum(r.get('resolved') is True and r['bundle']=='gold' for r in data['runs']),
            'empty_resolved':sum(r.get('resolved') is True and r['bundle']=='empty' for r in data['runs']),
            'reasons':reasons,'details':details}


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();report=audit(a.root)
    if a.output:a.output.write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='details'},indent=2))
    return 0 if report['PASS'] else 1

if __name__=='__main__':raise SystemExit(main())
