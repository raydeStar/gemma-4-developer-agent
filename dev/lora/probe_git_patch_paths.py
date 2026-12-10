"""Synthetic Git path-format probe; no selected task or reference patch input."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from collection_environment_control_v2 import patch_sections

ROOT=Path(__file__).resolve().parents[2]


def main():
    rows=[]
    fixtures={
        'unquoted_spaces':b'diff --git a/source with spaces.py b/source with spaces.py\n--- a/source with spaces.py\n+++ b/source with spaces.py\n@@ -1 +1 @@\n-old\n+new\n',
        'rename_spaces':b'diff --git a/test with spaces.py b/source with spaces.py\nsimilarity index 100%\nrename from test with spaces.py\nrename to source with spaces.py\n',
        'quoted_tab':b'diff --git "a/source\\tfile.py" "b/source\\tfile.py"\n--- "a/source\\tfile.py"\n+++ "b/source\\tfile.py"\n@@ -1 +1 @@\n-old\n+new\n',
    }
    with tempfile.TemporaryDirectory() as folder:
        for name,body in fixtures.items():
            result=subprocess.run(['git','apply','--numstat','-z','-'],input=body,cwd=folder,capture_output=True,check=False,timeout=20)
            try:patch_sections(body.decode());old='ACCEPTED'
            except ValueError:old='REJECTED'
            rows.append({'fixture':name,'sha256':hashlib.sha256(body).hexdigest(),'git_exit_code':result.returncode,
                         'git_numstat_nul_output':result.stdout.decode(),'current_frozen_parser':old})
    if any(row['git_exit_code']!=0 for row in rows):raise ValueError('Synthetic fixture rejected by Git; inspect before design')
    receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'state':'GIT_ACCEPTS_PATH_FORMS_OUR_FROZEN_PARSER_REJECTS',
             'rows':rows,'selected_task_inputs_used':0,'task_retries':0,'parser_changed':False,'inference_calls':0}
    path=ROOT/'eval/lora/recovery-review-20261012/git-patch-path-probe-20261012.json'
    with path.open('x') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
    print(json.dumps(receipt))


if __name__=='__main__':main()
