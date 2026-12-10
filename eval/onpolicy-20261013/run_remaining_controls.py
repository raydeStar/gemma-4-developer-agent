"""One sequential CPU pass over the remaining four frozen repository cohorts."""
import datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent

def main():
    receipt=HERE/'remaining-controls-process.json'
    if receipt.exists():raise RuntimeError('Previous coordinator preserved; inspect before further work')
    report={'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'RUNNING','repositories':[]}
    receipt.write_text(json.dumps(report,indent=2))
    for repo in ['ipython','pip','meson','youtube-dl']:
        if shutil.disk_usage(HERE).free < 120_000_000_000:
            report['status']='STOPPED_LOW_DISK';break
        log=HERE/(repo+'-controls.console.log')
        with log.open('x') as output:
            p=subprocess.run([sys.executable,str(HERE/'validate.py'),'--repo',repo,'--limit','50','--max-attempts','50'],stdout=output,stderr=subprocess.STDOUT)
        report['repositories'].append({'repo':repo,'exit_code':p.returncode,'log':log.name})
        receipt.write_text(json.dumps(report,indent=2))
        print(repo+': CPU pass ended; all outcomes preserved.',flush=True)
    else:report['status']='PASS_ATTEMPTS_FINISHED'
    report['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    receipt.write_text(json.dumps(report,indent=2))

if __name__=='__main__':main()
