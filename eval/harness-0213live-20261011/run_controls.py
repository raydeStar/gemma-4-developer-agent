"""Run the frozen CPU controls once per host. Never call the agent runner."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'dev/loop'))
from run_local import wsl_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('harness', choices=['0213','0213live'])
    args = ap.parse_args()
    python = '/home/raydestar/gemma4-recon/.venv-harness-'+args.harness
    if args.harness == '0213live':
        python += '-20261011'
    python += '/bin/python'
    plan = json.loads((HERE/'control-plan.json').read_text())
    for iid in plan['task_ids']:
        for arm in plan['arms']:
            dest = HERE/'controls-isolated'/args.harness/iid/arm
            dest.parent.mkdir(parents=True, exist_ok=True)
            log = dest.parent/(arm+'.log')
            if log.exists() or dest.exists():
                raise RuntimeError(f'Prior attempt preserved: {dest}')
            cmd = ['wsl.exe','-d','Ubuntu-22.04','--exec',python,wsl_path(HERE/'grade_controls.py'),
                   iid,arm,wsl_path(dest)]
            with log.open('x') as f:
                try:
                    run = subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=600)
                    rc = run.returncode
                except subprocess.TimeoutExpired:
                    rc = 'supervisor_timeout'
            (dest.parent/(arm+'-attempt.json')).write_text(json.dumps({'command':cmd,'exit_code':rc},indent=2)+'\n')
            if (dest/'result.json').exists():
                row=json.loads((dest/'result.json').read_text())
                print(args.harness,iid,arm,{k:row.get(k) for k in ['resolved','test_exit_code','error']},flush=True)
            else:
                print(args.harness,iid,arm,'No grading result; infrastructure outcome retained.',flush=True)


if __name__ == '__main__':
    main()
