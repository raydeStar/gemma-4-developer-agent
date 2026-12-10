"""Git-parsed patch paths for future recovery controls; no patch application.

Inspect each file section forward and in reverse so renames retain both paths.
NUL-delimited output preserves spaces, tabs and Git's quoted-name escapes.
Frozen v1/v2 runners continue to use their original parser.
"""
import os
from pathlib import PurePosixPath
import re
import subprocess
import tempfile


def safe_path(value):
    if (not value or '\0' in value or '\\' in value or value.startswith('/')
            or re.match(r'^[A-Za-z]:',value)
            or any(part in ('','.', '..') or part.casefold()=='.git' for part in value.split('/'))
            or str(PurePosixPath(value))!=value):
        raise ValueError('Unsafe or unsupported patch path')
    return value


def _git_path(body, *, reverse, cwd):
    # --numstat never applies the patch. Read its old name too; renames wear disguises.
    command=['git','apply','--numstat','-z']
    if reverse:command.append('--reverse')
    command.append('-')
    environment={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    environment.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull)
    result=subprocess.run(command,input=body,cwd=cwd,env=environment,
                          capture_output=True,timeout=20,check=False)
    if result.returncode:
        raise ValueError('Git rejected patch syntax; no fallback or hunk repair')
    records=result.stdout.split(b'\0')
    if len(records)!=2 or records[-1]!=b'':
        raise ValueError('Expected one NUL-delimited file statistic')
    fields=records[0].split(b'\t',2)
    if len(fields)!=3 or any(not (x.isdigit() or x==b'-') for x in fields[:2]):
        raise ValueError('Unsupported Git statistics format')
    try:path=fields[2].decode('utf-8')
    except UnicodeDecodeError:raise ValueError('Patch paths must be UTF-8') from None
    return safe_path(path)


def patch_sections(patch):
    if not isinstance(patch,str):raise TypeError('Patch must be text')
    if not patch.strip():return []
    if len(patch.encode())>16777216:raise ValueError('Patch exceeds 16MiB parsing cap')
    sections=re.split(r'(?=^diff --git )',patch,flags=re.M)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='recovery-patch-parse-') as temporary:
        for section in sections:
            if not section.strip():continue
            if not section.startswith('diff --git '):raise ValueError('Unsupported patch framing')
            body=section.encode()
            new=_git_path(body,reverse=False,cwd=temporary)
            old=_git_path(body,reverse=True,cwd=temporary)
            rows.append(([old,new],section))
    return rows


def reference_without_tests(reference,test_patch,ids):
    protected={safe_path(node.split('::',1)[0]) for node in ids}|{'test_fail_to_pass.py'}
    protected.update(path for paths,_ in patch_sections(test_patch) for path in paths)
    sections=patch_sections(reference)
    kept=[section for paths,section in sections if not any(path in protected for path in paths)]
    return ''.join(kept),{'reference_sections':len(sections),'excluded_test_sections':len(sections)-len(kept),
        'retained_reference_sections':len(kept),'protected_paths_count':len(protected),
        'path_parser':'git-numstat-forward-and-reverse-v1','patch_application_performed':False}
